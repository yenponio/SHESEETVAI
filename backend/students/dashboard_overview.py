"""Read-only Dashboard statistics and PDF reports (see report_pdf.py).

Every number is counted from database rows. Nothing here authorizes the gate,
records offenses or sends mail.

Definitions (shown to OSA in the UI as well):
- Official violation: a ViolationReport with confirmed_entry=True. Each one is
  one minor violation; every 3 per student = 1 major equivalent (offenses.py).
- Compliance uses the final OSA decision on each AI inspection:
  REJECTED (OSA: no violation) = compliant; CONFIRMED_ALLOW / CONFIRMED_DENY /
  historical CONFIRMED = non-compliant; PENDING = not reviewed, excluded from the rate.
"""
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.db.models import Count
from django.db.models import OuterRef, Subquery
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .academic_periods import Scope, ScopeError, resolve_scope
from .models import AccessAttempt, AIInspection, GateCycle, Student, ViolationReport

MAJOR_THRESHOLD = 3
COMPLIANT = ("REJECTED",)
NON_COMPLIANT = ("CONFIRMED_ALLOW", "CONFIRMED_DENY", "CONFIRMED")
NOT_ENTERED = ("WALKED_AWAY", "CANCELLED", "UNCERTAIN")
PERIODS = {"today": "Today", "week": "This week", "month": "This month", "all": "All time"}
MAX_RANGE_DAYS = 3660


class PeriodError(ValueError):
    pass


def resolve_period(request):
    """Return (key, label, start_date, end_date); dates are inclusive, None = all time."""
    today = timezone.localdate()
    start_text, end_text = request.GET.get("start"), request.GET.get("end")
    if start_text or end_text:
        try:
            start = date.fromisoformat(start_text or end_text)
            end = date.fromisoformat(end_text or start_text)
        except ValueError as error:
            raise PeriodError("Dates must use YYYY-MM-DD.") from error
        if start > end:
            raise PeriodError("The start date must be on or before the end date.")
        if (end - start).days > MAX_RANGE_DAYS:
            raise PeriodError("The date range is too long.")
        return "custom", f"{start.isoformat()} to {end.isoformat()}", start, end
    key = request.GET.get("period", "today")
    if key not in PERIODS:
        raise PeriodError("period must be today, week, month or all.")
    if key == "today":
        return key, PERIODS[key], today, today
    if key == "week":
        return key, PERIODS[key], today - timedelta(days=today.weekday()), today
    if key == "month":
        return key, PERIODS[key], today.replace(day=1), today
    return key, PERIODS[key], None, None


def in_range(queryset, field, start, end):
    if start is None:
        return queryset
    zone = timezone.get_default_timezone()
    lower = timezone.make_aware(datetime.combine(start, time.min), zone)
    upper = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min), zone)
    return queryset.filter(**{f"{field}__gte": lower, f"{field}__lt": upper})


def violation_types(reports):
    counter = Counter()
    for text in reports.values_list("violation_type", flat=True):
        for item in str(text or "").split(","):
            if item.strip():
                counter[item.strip()] += 1
    return counter


def compliance_of(status):
    if status in COMPLIANT:
        return "Compliant"
    if status in NON_COMPLIANT:
        return "Non-compliant"
    return "Pending review"


def overview(start, end, scope=None):
    """Counts for one academic period (default: the active one). "all_time" totals
    mean the whole period; with no period configured they cover every record."""
    scope = scope or Scope.current()
    official = scope.apply(ViolationReport.objects.filter(confirmed_entry=True))
    totals = official.values("student_id", "student__archived_at").annotate(total=Count("pk"))
    per_student = [row["total"] for row in totals]
    active_totals = [row["total"] for row in totals if row["student__archived_at"] is None]
    period_reports = in_range(official, "report_time", start, end)
    types = violation_types(period_reports)
    type_total = sum(types.values())

    attempts = in_range(scope.apply(AccessAttempt.objects.all()), "scan_time", start, end)
    cycles = GateCycle.objects.filter(attempt__in=attempts)

    inspections = in_range(scope.apply(AIInspection.objects.all()), "detected_at", start, end)
    compliant = inspections.filter(confirmation_status__in=COMPLIANT).count()
    non_compliant = inspections.filter(confirmation_status__in=NON_COMPLIANT).count()
    reviewed = compliant + non_compliant
    roster = Student.objects.filter(archived_at__isnull=True)
    latest_review = scope.apply(AIInspection.objects.all()).filter(
        student_id=OuterRef("pk"), confirmation_status__in=COMPLIANT + NON_COMPLIANT
    ).order_by("-detected_at", "-pk").values("confirmation_status")[:1]
    compliant_students = roster.annotate(last_review=Subquery(latest_review)).filter(
        last_review__in=COMPLIANT).count()
    return {
        "students": {
            "total": roster.count(),
            "compliant": compliant_students,
            "with_violations": len(active_totals),
            "at_major_threshold": sum(1 for total in active_totals if total >= MAJOR_THRESHOLD),
        },
        "violations": {
            "period_total": period_reports.count(),
            "all_time_minor": sum(per_student),
            "all_time_major_equivalents": sum(total // MAJOR_THRESHOLD for total in per_student),
            "types_total": type_total,
            "top_types": [{"type": name, "count": count,
                           "share": round(count / type_total * 100, 1) if type_total else 0}
                          for name, count in sorted(types.items(), key=lambda item: (-item[1], item[0]))[:5]],
        },
        "gate": {
            "scans": attempts.count(),
            "entered": attempts.filter(entered=True).count(),
            "denied": cycles.filter(outcome="DENIED").count(),
            "not_entered": cycles.filter(outcome__in=NOT_ENTERED).count(),
            "in_progress": cycles.filter(outcome="PENDING").count(),
        },
        "compliance": {
            "inspections": inspections.count(),
            "compliant": compliant,
            "non_compliant": non_compliant,
            "pending": inspections.exclude(confirmation_status__in=COMPLIANT + NON_COMPLIANT).count(),
            "rate": round(compliant / reviewed * 100, 1) if reviewed else None,
            "ai_pass": inspections.filter(ai_result="PASS").count(),
            "ai_violation": inspections.filter(ai_result="VIOLATION").count(),
        },
    }


@require_GET
@never_cache
def dashboard_overview(request):
    try:
        key, label, start, end = resolve_period(request)
        scope = resolve_scope(request)
    except (PeriodError, ScopeError) as error:
        return JsonResponse({"success": False, "message": str(error)}, status=400)
    return JsonResponse({
        "success": True,
        "period": {"key": key, "label": label,
                   "start": start.isoformat() if start else None,
                   "end": end.isoformat() if end else None},
        "academic_period": scope.payload(),
        "generated_at": timezone.localtime().isoformat(),
        **overview(start, end, scope),
    })




# =========================================================
# PDF REPORTS
# =========================================================
#
# All four Reports-page reports are PDF documents built by
# report_pdf.py. Summary numbers reuse overview() so they
# match the previews shown on the Reports cards.
#
# =========================================================

@require_GET
@never_cache
def report_download(request, kind):
    from .report_pdf import REPORT_BUILDERS, build_report
    if kind not in REPORT_BUILDERS:
        return JsonResponse({"success": False, "message": "Unknown report"}, status=404)
    try:
        key, label, start, end = resolve_period(request)
        scope = resolve_scope(request)
    except (PeriodError, ScopeError) as error:
        return JsonResponse({"success": False, "message": str(error)}, status=400)
    filename, pdf = build_report(kind, start, end, scope)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
