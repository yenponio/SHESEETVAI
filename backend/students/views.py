import json

import logging

from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import api_view

from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction

from .models import (
    Student,
    OSAAccount,
    AccessAttempt,
    EntryLog,
    ViolationReport,
    Violation,
    AIInspection,
    GateController,
    GateCycle,
    SystemSetting,
)

from .serializers import StudentSerializer, StudentWriteSerializer
from .osa_auth import verify_osa_account
from .dress_rules import rainy_mode_active, split_excused
from .gate import (GateError, auto_open_on_pass, queue_attempt, save_violation, lock_database,
                   cancelled_attempt, CANCELLED_OUTCOMES, bridge_running)


logger = logging.getLogger("students.views")


def validation_failure(errors):
    # Keep the API's {"success": False, "message": ...} shape for the frontend.
    field, messages = next(iter(errors.items()))
    message = messages[0] if isinstance(messages, list) and messages else str(messages)
    return Response({"success": False, "message": str(message), "field": field,
                     "errors": errors}, status=status.HTTP_400_BAD_REQUEST)


class StudentWriteMixin:
    """Validate with StudentWriteSerializer, respond with the normal student row."""

    def get_serializer_context(self):
        # Read the barcode setting once per request, not once per student.
        context = super().get_serializer_context()
        context["barcode_enabled"] = SystemSetting.current().barcode_enabled
        return context

    def save_student(self, instance=None, partial=False, created=False):
        context = self.get_serializer_context()
        writer = StudentWriteSerializer(instance, data=self.request.data,
                                        partial=partial, context=context)
        if not writer.is_valid():
            return validation_failure(writer.errors)
        student = writer.save()
        return Response(StudentSerializer(student, context=context).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


# =========================================================
# STUDENT LIST / ADD STUDENT
# =========================================================

class StudentList(StudentWriteMixin, generics.ListCreateAPIView):
    queryset = Student.objects.filter(archived_at__isnull=True)
    serializer_class = StudentSerializer

    def create(self, request, *args, **kwargs):
        return self.save_student(created=True)


# =========================================================
# STUDENT DETAIL / EDIT INFO
# =========================================================
#
# PATCH accepts JSON or multipart (for a new ID photo).
# There is deliberately no DELETE: scans, entries and
# offense history belong to the student record.
#
# =========================================================

class StudentDetail(StudentWriteMixin, generics.RetrieveUpdateAPIView):
    queryset = Student.objects.filter(archived_at__isnull=True)
    serializer_class = StudentSerializer
    http_method_names = ["get", "patch", "options"]

    def update(self, request, *args, **kwargs):
        return self.save_student(self.get_object(), partial=True)


# =========================================================
# ROSTER REMOVAL AND LOGIN
# =========================================================

class ArchiveStudent(APIView):
    """Remove from the active roster without cascading into access or case history."""

    def post(self, request, pk):
        # Same administrator confirmation as academic-period changes: the OSA
        # password is verified here against the stored hash, never in the browser.
        from .academic_periods import confirmed_admin
        rejected = confirmed_admin(request)
        if rejected:
            return rejected
        student = Student.objects.filter(pk=pk, archived_at__isnull=True).first()
        if not student:
            return Response({"success": False, "message": "This student is not on the active roster."}, status=404)
        # Soft delete: scans, inspections, violations and reports keep pointing at this row.
        Student.objects.filter(pk=pk, archived_at__isnull=True).update(archived_at=timezone.now())
        logger.warning("Student removed from roster: %s (id %s) by %s", student.student_number, pk,
                       str(request.data.get("email") or "").strip())
        return Response({"success": True})


@api_view(["GET"])
def list_osa_accounts(request):
    """Accounts whose password can be reset from System Settings (emails and roles only)."""
    from .models import OSAAccount
    rows = OSAAccount.objects.order_by("role", "email").values("email", "role")
    return Response({"accounts": [{"email": r["email"], "role": r["role"]} for r in rows]})


@api_view(["POST"])
def change_osa_password(request):
    """Change a password. Your own: confirm with your current password. Another
    account (OSA or guard): only an OSA account may do it, confirmed with its own
    password. The new password is stored only as a hash and never logged."""
    from .models import OSAAccount
    from .osa_auth import hash_password
    admin = verify_osa_account(request.data.get("email"), request.data.get("current_password"))
    if not admin:
        return Response({"success": False, "field": "current_password",
                         "message": "Your password is incorrect. Nothing was changed."}, status=403)
    target_email = str(request.data.get("target_email") or "").strip()
    target = admin
    if target_email and target_email.lower() != admin.email.lower():
        if admin.role != "OSA":
            return Response({"success": False, "field": "target_email",
                             "message": "Only an OSA account can reset another account's password."}, status=403)
        target = OSAAccount.objects.filter(email__iexact=target_email).first()
        if not target:
            return Response({"success": False, "field": "target_email",
                             "message": "That account no longer exists."}, status=404)
    new = str(request.data.get("new_password") or "")
    if len(new) < 8:
        return Response({"success": False, "field": "new_password",
                         "message": "Use at least 8 characters for the new password."}, status=400)
    if target == admin and new == str(request.data.get("current_password") or ""):
        return Response({"success": False, "field": "new_password",
                         "message": "The new password must be different from the current one."}, status=400)
    target.password = hash_password(new)
    target.save(update_fields=["password"])
    logger.warning("Password changed for %s by %s", target.email, admin.email)
    if target == admin:
        return Response({"success": True, "message": "Password changed. Use the new password from now on."})
    return Response({"success": True, "message": f"Password reset for {target.email}."})


class LoginView(APIView):

    def post(self, request):
        account = verify_osa_account(request.data.get("email"), request.data.get("password"))

        if account:
            return Response(
                {
                    "success": True,
                    "email": account.email,
                    "role": account.role,
                    "message": "Login successful"
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "success": False,
                "message": "Invalid email or password"
            },
            status=status.HTTP_401_UNAUTHORIZED
        )


# =========================================================
# LATEST SCAN
# =========================================================

class LatestScanView(APIView):

    def get(self, request):
        attempt = AccessAttempt.objects.filter(
            processed=False, student__archived_at__isnull=True
        ).order_by("-scan_time").first()

        if not attempt:
            return Response({"success": False})

        student = attempt.student

        attempt.processed = True
        attempt.save()

        photo = None

        if student.display_photo:
            photo = request.build_absolute_uri(
                student.display_photo.url
            )

        return Response({
            "success": True,
            "student": {
                "id": student.student_number,
                "name": student.full_name,
                "college": student.college,
                "photo": photo
            }
        })


# =========================================================
# BARCODE SCAN
# =========================================================

class BarcodeScanView(APIView):

    def post(self, request):
        barcode = request.data.get("barcode")

        if barcode is not None:
            barcode = str(barcode).strip()

        if not barcode:
            return Response(
                {
                    "success": False,
                    "message": "No barcode provided"
                },
                status=status.HTTP_400_BAD_REQUEST
            )



        # OSA can disable student ID barcodes in System Settings. Reject
        # before any lookup so no gate cycle is reserved and no camera starts.
        if not SystemSetting.current().barcode_enabled:
            print("BARCODE REJECTED: student ID barcodes are disabled")
            return Response(
                {
                    "success": False,
                    "code": "BARCODE_DISABLED",
                    "message": "Student ID barcode scanning is currently disabled. Please ask the OSA for assistance."
                },
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            student = Student.objects.get(
                barcode=barcode, archived_at__isnull=True
            )

            # An ID with an open lost report is blocked until OSA marks it
            # found or replaced. Rejected before any gate cycle is reserved.
            if student.lost_id_reports.filter(status="LOST").exists():
                return Response(
                    {
                        "success": False,
                        "code": "ID_REPORTED_LOST",
                        "message": "This ID has been reported lost and cannot be used. Please go to the OSA."
                    },
                    status=status.HTTP_403_FORBIDDEN
                )

            # Valid ID reserves a closed gate cycle; only OSA can queue OPEN.
            try:
                attempt, hardware_gate = queue_attempt(student, barcode)
            except GateError as error:
                return Response({"success": False, "message": str(error),
                                 "code": error.code}, status=409)

            photo = None

            if student.display_photo:
                photo = request.build_absolute_uri(
                    student.display_photo.url
                )

            return Response(
                {
                    "success": True,
                    "student": {
                        "id": student.student_number,
                        "name": student.full_name,
                        "college": student.college,
                        "photo": photo
                    },
                    "attempt_id": attempt.id,
                    "hardware_gate": hardware_gate
                },
                status=status.HTTP_200_OK
            )

        except Student.DoesNotExist:

            return Response(
                {
                    "success": False,
                    "message": "Barcode not registered",
                    "barcode": barcode
                },
                status=status.HTTP_404_NOT_FOUND
            )


# =========================================================
# RECEIVE AI RESULT
# =========================================================

@api_view(["POST"])
@transaction.atomic
def receive_ai_result(request):
    lock_database()
    student_number = request.data.get("student_number")
    result_status = request.data.get("status")
    violations = request.data.get("violations", [])
    attempt_id = request.data.get("attempt_id")
    screenshot = request.FILES.get("screenshot")

    if not student_number:
        return Response(
            {
                "success": False,
                "message": "student_number is required"
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    # Normalize status
    if result_status:
        result_status = str(
            result_status
        ).strip().upper()

    # Normalize violations
    if isinstance(violations, str):
        try:
            violations = json.loads(violations)

        except json.JSONDecodeError:
            violations = [
                item.strip()
                for item in violations.split(",")
                if item.strip()
            ]

    if not isinstance(violations, list):
        violations = []

    # Find student
    try:
        student = Student.objects.get(
            student_number=student_number
        )

    except Student.DoesNotExist:
        return Response(
            {
                "success": False,
                "message": "Student not found"
            },
            status=status.HTTP_404_NOT_FOUND
        )

    # Bind every result to the exact scan; never guess the latest student attempt.
    try:
        if isinstance(attempt_id, bool) or not str(attempt_id).isdigit():
            raise ValueError
        attempt = AccessAttempt.objects.get(id=int(attempt_id), student=student)
    except (ValueError, TypeError, AccessAttempt.DoesNotExist):
        return Response({"success": False, "message": "A valid attempt_id for this student is required"}, status=400)
    if cancelled_attempt(attempt.pk):
        return Response({"success": True, "ignored": True, "message": "Entry was cancelled"})
    if AIInspection.objects.filter(attempt=attempt).exists():
        return Response({"success": True, "ignored": True, "message": "Inspection already received"})

    # =====================================================
    # AI RESULT = VIOLATION
    # =====================================================

    if result_status in ("VIOLATION", "PASS"):

        # Rainy Day Mode: footwear is excused, never counted as a violation.
        counted, excused = split_excused(violations if result_status == "VIOLATION" else [], rainy_mode_active())
        if result_status == "VIOLATION" and excused and not counted:
            result_status = "PASS"

        # AI result is only suspected.
        # OSA must confirm before it becomes a real violation.
        inspection = AIInspection.objects.create(
            student=student,
            attempt=attempt,
            ai_result=result_status,
            violations=counted if result_status == "VIOLATION" else [],
            excused_violations=excused,
            screenshot=screenshot,
            confirmation_status="PENDING"
        )
        # AI PASS opens the gate automatically (System Settings switch, on by default).
        opened = auto_open_on_pass(inspection)

        return Response(
            {
                "success": True,
                "message": (
                    "AI passed the student; gate opening automatically" if opened
                    else "AI result sent to OSA for confirmation"
                ),
                "auto_opened": opened,
                "inspection_id": inspection.id,
                "confirmation_status": (
                    inspection.confirmation_status
                )
            },
            status=status.HTTP_201_CREATED
        )

    return Response(
        {
            "success": False,
            "message": "Status must be PASS or VIOLATION"
        },
        status=status.HTTP_400_BAD_REQUEST
    )


# =========================================================
# GET LATEST PENDING OSA INSPECTION
# =========================================================

@api_view(["GET"])
def latest_pending_inspection(request):
    inspection = AIInspection.objects.filter(
        confirmation_status="PENDING",
        attempt__isnull=False,
    ).exclude(attempt__gate_cycle__outcome__in=CANCELLED_OUTCOMES).select_related(
        "student",
        "attempt"
    ).order_by("-detected_at").first()

    if not inspection:
        return Response({
            "success": False,
            "message": "No pending AI inspections"
        })

    student = inspection.student

    student_photo = None

    if student.display_photo:
        student_photo = request.build_absolute_uri(
            student.display_photo.url
        )

    screenshot_url = None

    if inspection.screenshot:
        screenshot_url = request.build_absolute_uri(
            inspection.screenshot.url
        )

    return Response({
        "success": True,
        "inspection": {
            "id": inspection.id,
            "attempt_id": inspection.attempt_id,
            "student": {
                "student_number": student.student_number,
                "name": student.full_name,
                "college": student.college,
                "photo": student_photo
            },
            "ai_result": inspection.ai_result,
            "violations": inspection.violations,
            "excused_violations": inspection.excused_violations,
            "screenshot": screenshot_url,
            "confirmation_status": (
                inspection.confirmation_status
            ),
            "detected_at": inspection.detected_at
        }
    })


# =========================================================
# SAVE CONFIRMED VIOLATION IF READY
# =========================================================
#
# A violation becomes permanent ONLY when:
#
# 1. OSA confirmed it.
# 2. Student actually entered campus.
#
# Compatibility wrapper for internal callers; all finalization guards live in
# gate.save_violation. The OSA review endpoint never calls this function.
#
# =========================================================

def save_confirmed_violation_if_ready(inspection):
    return save_violation(inspection.pk)


# =========================================================
# OSA REVIEW AI INSPECTION
# =========================================================

@api_view(["POST"])
@transaction.atomic
def review_ai_inspection(request):
    lock_database()
    inspection_id = request.data.get("inspection_id")
    decision = request.data.get("decision")

    if decision:
        decision = str(
            decision
        ).strip().upper()

    if not inspection_id:
        return Response(
            {
                "success": False,
                "message": "inspection_id is required"
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    if decision not in ("YES", "NO", "DENY"):
        return Response({"success": False, "message": "decision must be YES, NO or DENY"}, status=400)
    try:
        inspection = AIInspection.objects.select_related("attempt", "student").get(pk=inspection_id)
    except (AIInspection.DoesNotExist, ValueError, TypeError):
        return Response({"success": False, "message": "AI inspection not found"}, status=404)
    # Serialized by the controller write lock; retries cannot authorize another OPEN.
    if inspection.confirmation_status != "PENDING":
        return Response({"success": False, "message": "Inspection has already been reviewed",
                         "confirmation_status": inspection.confirmation_status}, status=400)
    attempt = inspection.attempt
    cycle = GateCycle.objects.filter(attempt=attempt).first() if attempt else None
    controller = GateController.objects.get(pk=1)
    if (not cycle or cycle.phase != "WAITING_OSA" or cycle.outcome != "PENDING" or
            controller.active_cycle_id != cycle.pk or attempt.entered or attempt.gate_opened):
        return Response({"success": False, "message": "Attempt is no longer awaiting OSA review"}, status=409)
    if decision != "DENY" and (not controller.enabled or not controller.ready or
                               not bridge_running(controller)):
        return Response({"success": False, "code": "GATE_OFFLINE",
                         "message": "Gate is offline. Decision not saved; ask the operator for assistance."}, status=409)
    inspection.confirmation_status = {
        "YES": "CONFIRMED_ALLOW", "NO": "REJECTED", "DENY": "CONFIRMED_DENY",
    }[decision]
    inspection.reviewed_at = timezone.now()
    # Optional: the OSA account that recorded the decision and remarks.
    reviewer = OSAAccount.objects.filter(email__iexact=str(request.data.get("reviewer_email") or "").strip()).first()
    inspection.reviewed_by = reviewer if request.data.get("reviewer_email") else None
    inspection.remarks = str(request.data.get("remarks") or "").strip()[:500]
    inspection.save(update_fields=["confirmation_status", "reviewed_at", "reviewed_by", "remarks"])
    attempt.has_violation = decision != "NO"
    attempt.violation_type = (", ".join(inspection.violations) or "OSA-confirmed dress-code violation") if decision != "NO" else ""
    attempt.save(update_fields=["has_violation", "violation_type"])
    if decision == "DENY":
        cycle.phase, cycle.outcome = "CLOSED", "DENIED"
        cycle.message = "OSA denied entry. No official offense recorded."
        controller.active_cycle = None
        controller.save(update_fields=["active_cycle"])
    else:
        cycle.phase = "QUEUED"
        cycle.message = "OSA authorized opening; waiting for Uno acknowledgement."
    cycle.save(update_fields=["phase", "outcome", "message"])
    # No offense finalization here: only sensor-confirmed ENTERED can do that.
    return Response({"success": True, "decision": decision,
                     "attempt_id": attempt.pk,
                     "confirmation_status": inspection.confirmation_status,
                     "gate_opened": False, "entered": False,
                     "message": cycle.message})


# =========================================================
# CONFIRM ENTRY
# =========================================================
#
# Browser entry assertions are forbidden. The local Uno bridge processes
# HC-SR04 events through gate.apply_event instead.
#
# =========================================================

@api_view(["POST"])
def confirm_entry(request):
    return Response({
        "success": False,
        "message": "Entry confirmation is accepted only from the local USB gate bridge."
    }, status=403)
