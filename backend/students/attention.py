"""Dashboard "Needs attention" panel and the top-bar academic period chip.

Read-only. Every item is counted from database rows for the CURRENT academic
period (never a viewed archive): attention is about what OSA must act on now.
Hardware items that only the browser can see (camera service) are added by the
frontend from its own status checks.
"""
from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .academic_periods import Scope, active_period
from .dashboard_overview import MAJOR_THRESHOLD
from .gate import bridge_running
from .models import AcademicPeriod, AIInspection, GateController, LostIDReport, ViolationEmail, ViolationReport

RECENT_DAYS = 7
SEMESTER_ENDING_DAYS = 14
STALE_EMAIL_MINUTES = 15


def _local(value):
    return timezone.localtime(value).isoformat() if value else None


def newly_at_threshold(scope, since):
    """Students whose 3rd, 6th, 9th... official violation this period was recorded
    on or after `since` (they just reached a major-offense equivalent)."""
    reports = (scope.apply(ViolationReport.objects.filter(confirmed_entry=True))
               .select_related("student").order_by("report_time", "pk"))
    per_student = defaultdict(list)
    for report in reports:
        per_student[report.student_id].append(report)
    rows = []
    for items in per_student.values():
        student = items[0].student
        if student.archived_at:
            continue
        crossings = [items[index - 1] for index in range(MAJOR_THRESHOLD, len(items) + 1, MAJOR_THRESHOLD)]
        if crossings and crossings[-1].report_time >= since:
            rows.append({"student_number": student.student_number, "name": student.full_name,
                         "college": student.college, "total_minor": len(items),
                         "major_equivalents": len(items) // MAJOR_THRESHOLD,
                         "reached_at": _local(crossings[-1].report_time)})
    return sorted(rows, key=lambda row: row["reached_at"], reverse=True)


def period_chip():
    period = active_period()
    if period:
        days_left = (period.end_date - timezone.localdate()).days
        return {"state": "active", "label": period.label, "id": period.pk,
                "end_date": period.end_date.isoformat(), "days_left": days_left}
    scope = Scope.current()
    if scope.mode == "gap":
        return {"state": "between", "label": "Between semesters"}
    return {"state": "none", "label": "No active semester"}


@require_GET
@never_cache
def current_period(request):
    """Small payload for the top bar on every page."""
    return JsonResponse({"success": True, "period": period_chip()})


@require_GET
@never_cache
def attention(request):
    now = timezone.now()
    scope = Scope.current()
    chip = period_chip()
    items = []

    def add(key, level, title, detail, link, action, count=None, extra=None):
        items.append({"key": key, "level": level, "title": title, "detail": detail,
                      "link": link, "action": action, "count": count, **(extra or {})})

    pending = scope.apply(AIInspection.objects.filter(confirmation_status="PENDING"))
    pending_count = pending.count()
    if pending_count:
        oldest = pending.order_by("detected_at").first()
        add("pending_reviews", "high", "Inspections waiting for an OSA decision",
            f"Waiting since {timezone.localtime(oldest.detected_at).strftime('%I:%M %p')}.", "/chatbot", "Review now", pending_count)

    reached = newly_at_threshold(scope, now - timedelta(days=RECENT_DAYS))
    if reached:
        names = ", ".join(row["name"] for row in reached[:3]) + (f" and {len(reached) - 3} more" if len(reached) > 3 else "")
        add("major_threshold", "high", "Students who just reached a major offense",
            f"Last {RECENT_DAYS} days: {names.rstrip('.')}.", "/students", "View students", len(reached),
            {"students": reached})

    emails = scope.apply(ViolationEmail.objects.all(), "report__academic_period")
    failed = emails.filter(status__in=("FAILED", "SKIPPED")).count()
    if failed:
        add("failed_emails", "medium", "Violation emails not delivered",
            "Check the student's email address.",
            "/email-notifications", "Check emails", failed)
    smtp_ready = bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD and settings.DEFAULT_FROM_EMAIL)
    stuck = emails.filter(status="PENDING", created_at__lt=now - timedelta(minutes=STALE_EMAIL_MINUTES)).count()
    if stuck:
        add("stuck_emails", "medium", "Violation emails waiting to be sent",
            "Email sending is not set up yet." if not smtp_ready
            else "Start the email sender in System Settings.",
            "/email-notifications", "Check emails", stuck)

    lost = LostIDReport.objects.filter(status="LOST").count()
    if lost:
        add("lost_ids", "info", "Lost IDs reported",
            "Blocked at the scanner until found or replaced.", "/lost-ids", "Review", lost)

    controller = GateController.objects.filter(pk=1).first()
    connected = bool(controller and bridge_running(controller))
    if not connected or not controller.ready:
        add("gate_offline", "high", "Gate is offline",
            "ID scans won't work. Start the gate in System Settings.",
            "/settings", "Start gate")

    if chip["state"] == "active" and 0 <= chip["days_left"] <= SEMESTER_ENDING_DAYS \
            and not AcademicPeriod.objects.filter(scheduled=True).exists():
        add("semester_ending", "medium", "Semester ends soon",
            f"Ends in {chip['days_left']} day(s). Schedule the next semester.", "/academic-periods", "Academic periods")
    elif chip["state"] != "active":
        add("no_semester", "medium", "No active semester",
            "Set the current semester as active.",
            "/academic-periods", "Academic periods")

    order = {"high": 0, "medium": 1, "info": 2}
    items.sort(key=lambda item: order[item["level"]])
    return JsonResponse({"success": True, "generated_at": _local(now), "period": chip, "items": items})
