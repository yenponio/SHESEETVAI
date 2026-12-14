"""Lost student ID reports and the student ID barcode setting.

Neither endpoint touches gate, AI or offense state. The barcode setting is
enforced by BarcodeScanView and StudentSerializer.
"""
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import LostIDReport, Student, SystemSetting
from .ui_data import page_data

STATUSES = dict(LostIDReport.STATUS_CHOICES)
CLOSED_STATUSES = ("REPLACED", "RESOLVED")


def lost_id_row(report):
    student = report.student
    return {
        "id": report.pk,
        "student_number": student.student_number,
        "name": student.full_name,
        "college": student.college,
        "status": report.status,
        "status_label": report.get_status_display(),
        "notes": report.notes,
        "reported_at": timezone.localtime(report.reported_at).isoformat(),
        "resolved_at": timezone.localtime(report.resolved_at).isoformat() if report.resolved_at else None,
    }


# =========================================================
# LOST IDS - LIST / REPORT
# =========================================================
#
# GET  ?status=LOST|REPLACED|RESOLVED (optional), ?student_number=, ?page=
# POST {"student_number": "...", "notes": "..."} reports an ID as lost.
#
# =========================================================

@api_view(["GET", "POST"])
def lost_ids(request):
    if request.method == "POST":
        return report_lost_id(request)
    rows = LostIDReport.objects.select_related("student")
    wanted = str(request.GET.get("status", "")).upper()
    if wanted:
        if wanted not in STATUSES:
            return Response({"success": False, "message": "Unknown status filter"}, status=400)
        rows = rows.filter(status=wanted)
    if request.GET.get("student_number"):
        rows = rows.filter(student__student_number=request.GET["student_number"])
    result = page_data(rows, request, lost_id_row)
    counts = {key: 0 for key in STATUSES}
    for row in LostIDReport.objects.values_list("status", flat=True):
        counts[row] = counts.get(row, 0) + 1
    result["counts"] = counts
    return Response(result)


def report_lost_id(request):
    student_number = str(request.data.get("student_number") or "").strip()
    notes = str(request.data.get("notes") or "").strip()
    if not student_number:
        return Response({"success": False, "message": "student_number is required"}, status=400)
    if len(notes) > 200:
        return Response({"success": False, "message": "Notes must be 200 characters or fewer"}, status=400)
    student = Student.objects.filter(student_number=student_number).first()
    if not student:
        return Response({"success": False, "message": "Student not found"}, status=404)
    try:
        with transaction.atomic():
            report = LostIDReport.objects.create(student=student, notes=notes)
    except IntegrityError:
        return Response({"success": False, "message": "This student already has an open lost ID report"}, status=409)
    return Response({"success": True, "report": lost_id_row(report)}, status=status.HTTP_201_CREATED)


# =========================================================
# LOST IDS - CLOSE A REPORT
# =========================================================
#
# POST {"status": "REPLACED" | "RESOLVED"} on an open (LOST) report.
#
# =========================================================

@api_view(["POST"])
def lost_id_status(request, report_id):
    new_status = str(request.data.get("status") or "").upper()
    if new_status not in CLOSED_STATUSES:
        return Response({"success": False, "message": "status must be REPLACED or RESOLVED"}, status=400)
    with transaction.atomic():
        report = LostIDReport.objects.select_for_update().select_related("student").filter(pk=report_id).first()
        if not report:
            return Response({"success": False, "message": "Lost ID report not found"}, status=404)
        if report.status != "LOST":
            return Response({"success": False, "message": "This report is already closed",
                             "report": lost_id_row(report)}, status=409)
        report.status = new_status
        report.resolved_at = timezone.now()
        report.save(update_fields=["status", "resolved_at"])
    return Response({"success": True, "report": lost_id_row(report)})


# =========================================================
# STUDENT ID BARCODE SETTING
# =========================================================
#
# GET  -> {"barcode_enabled": bool, "updated_at": "..."}
# POST {"barcode_enabled": true|false}
#
# =========================================================

def setting_payload(setting):
    return {"success": True, "barcode_enabled": setting.barcode_enabled,
            "updated_at": timezone.localtime(setting.updated_at).isoformat()}


@api_view(["GET", "POST"])
def barcode_setting(request):
    setting = SystemSetting.current()
    if request.method == "POST":
        value = request.data.get("barcode_enabled")
        if not isinstance(value, bool):
            return Response({"success": False, "message": "barcode_enabled must be true or false"}, status=400)
        setting.barcode_enabled = value
        setting.save(update_fields=["barcode_enabled", "updated_at"])
    return Response(setting_payload(setting))


# =========================================================
# RAINY DAY MODE
# =========================================================
#
# GET  -> {"rainy_mode": bool, "date": "YYYY-MM-DD" | null}
# POST {"rainy_mode": true|false}. ON lasts until local midnight.
#
# =========================================================

def rainy_payload(setting):
    from .dress_rules import rainy_mode_active
    return {"success": True, "rainy_mode": rainy_mode_active(setting),
            "date": setting.rainy_mode_date.isoformat() if setting.rainy_mode_date else None,
            "updated_at": timezone.localtime(setting.updated_at).isoformat()}


@api_view(["GET", "POST"])
def rainy_setting(request):
    setting = SystemSetting.current()
    if request.method == "POST":
        value = request.data.get("rainy_mode")
        if not isinstance(value, bool):
            return Response({"success": False, "message": "rainy_mode must be true or false"}, status=400)
        setting.rainy_mode_date = timezone.localdate() if value else None
        setting.save(update_fields=["rainy_mode_date", "updated_at"])
    return Response(rainy_payload(setting))


# =========================================================
# AUTOMATIC ENTRY ON AI PASS
# =========================================================
#
# GET  -> {"auto_open_on_pass": bool}
# POST {"auto_open_on_pass": true|false}
#
# =========================================================

@api_view(["GET", "POST"])
def auto_pass_setting(request):
    setting = SystemSetting.current()
    if request.method == "POST":
        value = request.data.get("auto_open_on_pass")
        if not isinstance(value, bool):
            return Response({"success": False, "message": "auto_open_on_pass must be true or false"}, status=400)
        setting.auto_open_on_pass = value
        setting.save(update_fields=["auto_open_on_pass", "updated_at"])
    return Response({"success": True, "auto_open_on_pass": setting.auto_open_on_pass,
                     "updated_at": timezone.localtime(setting.updated_at).isoformat()})
