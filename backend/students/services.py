"""Start the USB gate bridge and the violation email sender from System Settings.

The backend runs on the OSA laptop, so it can open these programs in their own
console windows, exactly like hardware\\START_GATE.cmd and email\\START_EMAIL.cmd.
No password is needed. Safeguards:
- only requests from the laptop itself (127.0.0.1) are accepted;
- a program that is already running is never started twice;
- the gate starts only on a chosen, connected USB port, after the operator
  ticks both safety checks (motors CLOSED, Arduino Serial Monitor closed).
Stopping is done in the program's own window (closing it, or Ctrl+C), as before.
"""
import logging
import subprocess
import sys
from pathlib import Path

import psutil
from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .academic_periods import failure
from .gate import bridge_running
from .models import GateController

logger = logging.getLogger("students.services")
LOCAL_ADDRESSES = {"127.0.0.1", "::1", "localhost"}
# Arduino USB identifiers (official boards and clones): Uno, Mega 2560 and common CH340/CP210x bridges.
ARDUINO_VIDS = {0x2341, 0x2A03, 0x1A86, 0x10C4}


def _is_local(request):
    return request.META.get("REMOTE_ADDR", "") in LOCAL_ADDRESSES


def _serial_ports():
    try:
        from serial.tools.list_ports import comports
    except ImportError:
        return []
    return [{"device": port.device, "description": port.description or port.device,
             "arduino": port.vid in ARDUINO_VIDS or "arduino" in (port.description or "").lower()}
            for port in sorted(comports(), key=lambda item: item.device)]


def _email_sender_running():
    for process in psutil.process_iter(["cmdline"]):
        try:
            arguments = process.info["cmdline"] or []
        except (psutil.Error, OSError):
            continue
        if "send_violation_emails" in arguments and "--watch" in arguments:
            return True
    return False


def _gate_running():
    controller = GateController.objects.filter(pk=1).first()
    return bool(controller and bridge_running(controller)), bool(controller and controller.ready)


def _open_window(title, arguments):
    """Run manage.py <arguments> in a new console window (Windows) or detached (elsewhere)."""
    command = [sys.executable, str(Path(settings.BASE_DIR) / "manage.py"), *arguments]
    if sys.platform == "win32":
        # cmd /k keeps the window open afterwards so any message stays readable.
        return subprocess.Popen(["cmd", "/k", "title", title, "&&", *command], cwd=settings.BASE_DIR,
                                creationflags=subprocess.CREATE_NEW_CONSOLE)
    return subprocess.Popen(command, cwd=settings.BASE_DIR, start_new_session=True)


def _status():
    running, ready = _gate_running()
    return {
        "success": True,
        "gate": {"running": running, "ready": ready, "ports": _serial_ports()},
        "email": {"running": _email_sender_running(),
                  "smtp_configured": bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD
                                          and settings.DEFAULT_FROM_EMAIL)},
        "local": True,
    }


@api_view(["GET"])
def services_status(request):
    if not _is_local(request):
        return Response({"success": True, "local": False,
                         "message": "Gate and email can only be started on the OSA laptop itself."})
    return Response(_status())


@api_view(["POST"])
def start_gate(request):
    if not _is_local(request):
        return failure("The gate can only be started on the OSA laptop itself.", 403)
    if request.data.get("motors_closed") is not True or request.data.get("serial_monitor_closed") is not True:
        return failure("Tick both safety checks before starting the gate.", field="safety")
    port = str(request.data.get("port") or "").strip()
    if port not in {item["device"] for item in _serial_ports()}:
        return failure("Choose the gate's USB port from the list.", field="port")
    if _gate_running()[0]:
        return failure("The gate is already running.", 409)
    _open_window("SHESEETVAI gate bridge", ["gate_bridge", "--port", port, "--closed-reference"])
    logger.warning("Gate started from System Settings on %s", port)
    return Response({"success": True, "port": port,
                     "message": f"Gate starting on {port}. Wait for GATE READY in the gate window."})


@api_view(["POST"])
def start_email(request):
    if not _is_local(request):
        return failure("The email sender can only be started on the OSA laptop itself.", 403)
    if _email_sender_running():
        return failure("The email sender is already running.", 409)
    _open_window("SHESEETVAI email sender", ["send_violation_emails", "--watch"])
    logger.warning("Email sender started from System Settings")
    return Response({"success": True, "message": "Email sender started. Pending violation emails will be sent."})
