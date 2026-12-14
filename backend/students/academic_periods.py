"""Academic periods (academic year + semester) and semester scoping of records.

Semester-specific records: AccessAttempt (ID scans / gate passages), AIInspection,
ViolationReport (official violations; each is one minor offense) and Violation
(per-type rows). Everything hanging off them follows: EntryLog and GateCycle via
the attempt, ViolationEmail via the report. Offense counts (minor totals and
major equivalents) are computed from ViolationReport, so they follow too.

Shared / permanent data is never scoped: students (names, IDs, barcodes, emails,
colleges, photos), OSA accounts, lost-ID reports, system settings, gate state.

A semester change behaves like a reset of semester-specific data, but it is NOT
one. Nothing is deleted, truncated or moved:
- every new record is tagged with the active period (or its parent record's
  period, so one gate cycle never straddles two semesters);
- read endpoints show the active period by default, older periods on request;
- records created before periods existed are linked to a period only while
  still unlinked, and only when dated inside it. A linked record never moves.

Automatic transition (rollover): when the active period's end date has passed,
it is archived. If an admin has already scheduled the next period (password
confirmed, like activation), that period becomes active at the same moment.
Otherwise the system is "between semesters": new records stay unlinked, the
current views show only those (a fresh start), and they join the next period
when an admin activates it. rollover() runs before any record is tagged and
before any current-period read, and uses conditional updates so concurrent
requests cannot run the same transition twice.
"""
import logging
import re
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Max
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import (AcademicPeriod, AccessAttempt, AIInspection, EntryLog, Violation, ViolationEmail,
                     ViolationReport)
from .osa_auth import verify_osa_account

# Semester-specific models and the timestamp used to place records in time.
SCOPED_MODELS = (
    (AccessAttempt, "scan_time"),
    (AIInspection, "detected_at"),
    (ViolationReport, "report_time"),
    (Violation, "detected_at"),
)
TIMESTAMP_FIELD = {**{model: field for model, field in SCOPED_MODELS},
                   EntryLog: "attempt__scan_time", ViolationEmail: "report__report_time"}
SEMESTERS = dict(AcademicPeriod.SEMESTER_CHOICES)
YEAR_PATTERN = re.compile(r"^(\d{4})\s*[-–]\s*(\d{4})$")
MAX_PERIOD_DAYS = 366
GAP_LABEL = "Between semesters (no active academic period)"
logger = logging.getLogger("students.academic_periods")


# =========================================================
# AUTOMATIC TRANSITION
# =========================================================

def rollover(today=None):
    """Archive an active period whose end date has passed and start the scheduled
    next period, if any. Idempotent and safe to call on every request.
    Returns a list of what changed (for the management command and tests)."""
    today = today or timezone.localdate()
    changes = []
    with transaction.atomic():
        ended = AcademicPeriod.objects.select_for_update().filter(is_active=True, end_date__lt=today).first()
        if ended:
            # Conditional update: a concurrent request that already archived it changes nothing.
            if AcademicPeriod.objects.filter(pk=ended.pk, is_active=True).update(
                    is_active=False, archived_at=timezone.now()):
                changes.append(("archived", ended.label))
        if AcademicPeriod.objects.filter(is_active=True).exists():
            return changes
        upcoming = AcademicPeriod.objects.select_for_update().filter(scheduled=True, end_date__gte=today).first()
        # Start the scheduled period once its start date arrives, or straight away
        # when a semester has already ended (records made during the break belong
        # to the new semester, never to the old one).
        if upcoming and (upcoming.start_date <= today or AcademicPeriod.objects.filter(archived_at__isnull=False).exists()):
            gap_start = latest_archive_time()
            if AcademicPeriod.objects.filter(pk=upcoming.pk, scheduled=True, is_active=False).update(
                    is_active=True, scheduled=False, activated_at=timezone.now(), archived_at=None):
                upcoming.refresh_from_db()
                link_unassigned_records(upcoming, since=gap_start)
                changes.append(("activated", upcoming.label))
    return changes


def latest_archive_time():
    return AcademicPeriod.objects.aggregate(latest=Max("archived_at"))["latest"]


def active_period():
    rollover()
    return AcademicPeriod.objects.filter(is_active=True).first()


# =========================================================
# SCOPE: which period's records a read should show
# =========================================================

class Scope:
    """mode "all" = no filter (no period has ever been active: legacy behavior);
    "period" = one academic period; "none" = records not linked to any period;
    "gap" = between semesters: unlinked records created after the last archive."""

    def __init__(self, mode, period=None, since=None):
        self.mode, self.period, self.since = mode, period, since

    @classmethod
    def for_period(cls, period):
        return cls("period", period) if period else cls("none")

    @classmethod
    def current(cls):
        period = active_period()
        if period:
            return cls("period", period)
        since = latest_archive_time()
        return cls("gap", since=since) if since else cls("all")

    def apply(self, queryset, path="academic_period"):
        if self.mode == "period":
            return queryset.filter(**{path: self.period})
        if self.mode == "none":
            return queryset.filter(**{f"{path}__isnull": True})
        if self.mode == "gap":
            return queryset.filter(**{f"{path}__isnull": True, f"{TIMESTAMP_FIELD[queryset.model]}__gte": self.since})
        return queryset

    def payload(self):
        if self.mode == "period":
            return period_row(self.period)
        if self.mode == "none":
            return {"id": "none", "label": self.label, "status": "ARCHIVED"}
        if self.mode == "gap":
            return {"id": "current", "label": self.label, "status": "GAP"}
        return None

    @property
    def label(self):
        return {"period": self.period.label if self.period else None, "none": "Records before academic periods",
                "gap": GAP_LABEL}.get(self.mode)


class ScopeError(ValueError):
    pass


def resolve_scope(request):
    """?academic_period=<id> | none | current (default: the active period)."""
    value = str(request.GET.get("academic_period", "") or "current").strip().lower()
    if value == "current":
        return Scope.current()
    if value == "none":
        return Scope("none")
    if not value.isdigit():
        raise ScopeError("academic_period must be a period id, 'none' or 'current'.")
    period = AcademicPeriod.objects.filter(pk=int(value)).first()
    if not period:
        raise ScopeError("Academic period not found.")
    return Scope("period", period)


# =========================================================
# TAGGING NEW RECORDS (called from signals.py, pre_save)
# =========================================================

def period_for_new_record(instance):
    """Inherit the parent record's period; otherwise use the active period."""
    parent = None
    if isinstance(instance, AIInspection) and instance.attempt_id:
        parent = AccessAttempt.objects.filter(pk=instance.attempt_id).values_list("academic_period_id", flat=True).first()
    elif isinstance(instance, (ViolationReport, Violation)) and instance.inspection_id:
        parent = AIInspection.objects.filter(pk=instance.inspection_id).values_list("academic_period_id", flat=True).first()
    if parent:
        return parent
    rollover()
    return AcademicPeriod.objects.filter(is_active=True).values_list("pk", flat=True).first()


# =========================================================
# LINKING UNLINKED RECORDS (non-destructive)
# =========================================================

def date_bounds(period):
    zone = timezone.get_default_timezone()
    lower = timezone.make_aware(datetime.combine(period.start_date, time.min), zone)
    upper = timezone.make_aware(datetime.combine(period.end_date + timedelta(days=1), time.min), zone)
    return lower, upper


def link_unassigned_records(period, since=None):
    """Set academic_period only on still-unlinked records that are dated inside
    the period, or (on activation after a break) created since the last archive."""
    lower, upper = date_bounds(period)
    linked = {}
    for model, field in SCOPED_MODELS:
        unlinked = model.objects.filter(academic_period__isnull=True)
        count = unlinked.filter(**{f"{field}__gte": lower, f"{field}__lt": upper}).update(academic_period=period)
        if since:
            count += unlinked.filter(**{f"{field}__gte": since}).update(academic_period=period)
        linked[model.__name__] = count
    return linked


# =========================================================
# SERIALIZATION
# =========================================================

def local_iso(value):
    return timezone.localtime(value).isoformat() if value else None


def scope_counts(scope):
    return {
        "scans": scope.apply(AccessAttempt.objects.all()).count(),
        "inspections": scope.apply(AIInspection.objects.all()).count(),
        "violations": scope.apply(ViolationReport.objects.filter(confirmed_entry=True)).count(),
    }


def period_row(period, counts=False):
    row = {
        "id": period.pk,
        "academic_year": period.academic_year,
        "semester": period.semester,
        "semester_label": period.get_semester_display(),
        "label": period.label,
        "start_date": period.start_date.isoformat(),
        "end_date": period.end_date.isoformat(),
        "status": period.status,
        "is_active": period.is_active,
        "scheduled": period.scheduled,
        "activated_at": local_iso(period.activated_at),
        "archived_at": local_iso(period.archived_at),
    }
    if counts:
        row["counts"] = scope_counts(Scope.for_period(period))
        row["deletable"], row["delete_blocked_reason"] = deletion_check(period, row["counts"])
        row["editable"], row["edit_fields"], row["edit_blocked_reason"] = edit_rules(period)
    return row


# =========================================================
# DELETION RULES
# =========================================================
#
# A period may be deleted only when it is not active and no record of any
# semester-specific table points at it. Periods with records are history and
# are never deleted (the foreign keys are PROTECT, so the database refuses too).
#
# =========================================================

def edit_rules(period):
    """Return (editable, fields, reason). History is never relabelled: once records
    point at a period, its year, semester and start date are fixed."""
    if period.status == "ARCHIVED":
        return False, [], "Archived periods are kept as history and cannot be edited."
    if period.is_active:
        return True, ["end_date"], None
    if any(linked_record_counts(period).values()):
        return True, ["end_date"], None
    return True, ["academic_year", "semester", "start_date", "end_date"], None


def linked_record_counts(period):
    return {model.__name__: model.objects.filter(academic_period=period).count() for model, _ in SCOPED_MODELS}


def deletion_check(period, counts=None):
    """Return (allowed, reason). Counts every linked table, not only the summary counts."""
    if period.is_active:
        return False, "The active academic period cannot be deleted."
    if any(linked_record_counts(period).values()):
        if period.status == "ARCHIVED":
            return False, "This archived period has historical records, which are kept permanently."
        return False, "This period already has records linked to it, so it cannot be deleted. Review its records instead."
    return True, None


# =========================================================
# VALIDATION
# =========================================================

class PeriodValidationError(ValueError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def normalize_year(text):
    match = YEAR_PATTERN.match(str(text or "").strip())
    if not match:
        raise ValueError("Academic year must look like 2026-2027.")
    first, second = int(match.group(1)), int(match.group(2))
    if second != first + 1:
        raise ValueError("The second year must follow the first, for example 2026-2027.")
    if not 2000 <= first <= 2100:
        raise ValueError("Academic year is out of range.")
    return f"{first}-{second}"


def parse_day(text, name):
    try:
        return date.fromisoformat(str(text or "").strip())
    except ValueError as error:
        raise ValueError(f"{name} must be a valid date.") from error


def validate_period(data, instance=None):
    """Return cleaned fields or raise PeriodValidationError(field, message).
    instance = the period being edited (excluded from duplicate and overlap checks)."""
    errors = {}
    try:
        year = normalize_year(data.get("academic_year"))
    except ValueError as error:
        errors["academic_year"] = str(error)
    semester = str(data.get("semester") or "").upper()
    if semester not in SEMESTERS:
        errors["semester"] = "Choose 1st Semester, 2nd Semester or Summer."
    try:
        start = parse_day(data.get("start_date"), "Start date")
    except ValueError as error:
        errors["start_date"] = str(error)
    try:
        end = parse_day(data.get("end_date"), "End date")
    except ValueError as error:
        errors["end_date"] = str(error)
    if errors:
        field = next(iter(errors))
        raise PeriodValidationError(field, errors[field])
    if start >= end:
        raise PeriodValidationError("end_date", "The end date must be after the start date.")
    if (end - start).days > MAX_PERIOD_DAYS:
        raise PeriodValidationError("end_date", "An academic period cannot be longer than one year.")
    others = AcademicPeriod.objects.exclude(pk=instance.pk) if instance else AcademicPeriod.objects.all()
    if others.filter(academic_year=year, semester=semester).exists():
        raise PeriodValidationError("semester", f"{SEMESTERS[semester]} of A.Y. {year} already exists.")
    clash = others.filter(start_date__lte=end, end_date__gte=start).first()
    if clash:
        raise PeriodValidationError(
            "start_date", f"These dates overlap {clash.label} ({clash.start_date.isoformat()} to "
                          f"{clash.end_date.isoformat()}). Academic periods cannot overlap.")
    return {"academic_year": year, "semester": semester, "start_date": start, "end_date": end}


def failure(message, code=400, field=None):
    body = {"success": False, "message": message}
    if field:
        body["field"] = field
    return Response(body, status=code)


def confirmed_admin(request):
    """The OSA password is checked again for every semester change, so a stray
    click or an unattended browser cannot change or schedule a semester."""
    if request.data.get("confirm") is not True:
        return failure("Please confirm the change to the academic period.")
    email = str(request.data.get("email") or "").strip()
    password = str(request.data.get("password") or "")
    if not email or not password:
        return failure("Enter your OSA account password to confirm.", field="password")
    if not verify_osa_account(email, password):
        return failure("The password is incorrect. Nothing was changed.", 403, "password")
    return None


# =========================================================
# API: LIST / CREATE
# =========================================================
#
# GET  -> {"active", "scheduled", "periods", "unassigned", "between_semesters", ...}
# POST {"academic_year", "semester", "start_date", "end_date"} creates an
#      Upcoming period. It does not change the active period.
#
# =========================================================

@api_view(["GET", "POST"])
def academic_periods(request):
    rollover()
    if request.method == "POST":
        try:
            fields = validate_period(request.data)
        except PeriodValidationError as error:
            return failure(str(error), field=error.field)
        try:
            with transaction.atomic():
                period = AcademicPeriod.objects.create(**fields)
                linked = link_unassigned_records(period)
        except IntegrityError:
            return failure("This academic period already exists.", 409, "semester")
        return Response({"success": True, "period": period_row(period, counts=True), "linked": linked},
                        status=status.HTTP_201_CREATED)

    periods = list(AcademicPeriod.objects.all())
    active = next((period for period in periods if period.is_active), None)
    scheduled = next((period for period in periods if period.scheduled), None)
    current = Scope.current()
    return Response({
        "success": True,
        "active": period_row(active, counts=True) if active else None,
        "scheduled": period_row(scheduled) if scheduled else None,
        "between_semesters": {"since": local_iso(current.since), **scope_counts(current)} if current.mode == "gap" else None,
        "periods": [period_row(period, counts=True) for period in periods],
        "unassigned": scope_counts(Scope("none")),
        "semesters": [{"value": value, "label": label} for value, label in AcademicPeriod.SEMESTER_CHOICES],
        "today": timezone.localdate().isoformat(),
    })


# =========================================================
# API: ACTIVATE NOW, or SCHEDULE as the next semester
# =========================================================
#
# POST {"email", "password", "confirm": true, "mode": "now" | "schedule"}
#
# now: in one transaction the current active period becomes Archived (its
#      records stay as they are), the chosen period becomes Active, and
#      still-unlinked records dated inside it (or made during a break since
#      the last archive) are linked to it.
# schedule: the chosen Upcoming period starts automatically when the active
#      semester's end date passes (see rollover()). Replaces any earlier schedule.
# Nothing is deleted, and records already linked to a period never move.
#
# =========================================================

@api_view(["POST"])
def activate_academic_period(request, period_id):
    rejected = confirmed_admin(request)
    if rejected:
        return rejected
    mode = str(request.data.get("mode") or "now").lower()
    if mode not in ("now", "schedule"):
        return failure("mode must be 'now' or 'schedule'.")
    rollover()
    today = timezone.localdate()

    with transaction.atomic():
        period = AcademicPeriod.objects.select_for_update().filter(pk=period_id).first()
        if not period:
            return failure("Academic period not found.", 404)
        if period.is_active:
            return failure(f"{period.label} is already the active academic period.", 409)
        if period.end_date < today:
            return failure(f"{period.label} ended on {period.end_date.isoformat()}. "
                           "A semester that has already ended can be viewed, but not activated.", 409)

        if mode == "schedule":
            if period.status == "ARCHIVED":
                return failure("An archived period cannot be scheduled. Use Set as active instead.", 409)
            AcademicPeriod.objects.filter(scheduled=True).exclude(pk=period.pk).update(scheduled=False)
            period.scheduled = True
            period.save(update_fields=["scheduled"])
            active = AcademicPeriod.objects.filter(is_active=True).first()
            changes = rollover()  # starts now if no semester is running and it is due
            period.refresh_from_db()
            return Response({"success": True, "scheduled": period_row(period),
                             "active": period_row(active) if active else None, "changes": changes})

        now = timezone.now()
        gap_start = latest_archive_time() if not AcademicPeriod.objects.filter(is_active=True).exists() else None
        previous = AcademicPeriod.objects.select_for_update().filter(is_active=True).first()
        if previous:
            previous.is_active = False
            previous.archived_at = now
            previous.save(update_fields=["is_active", "archived_at"])
        period.is_active = True
        period.scheduled = False
        period.activated_at = now
        period.archived_at = None
        period.save(update_fields=["is_active", "scheduled", "activated_at", "archived_at"])
        linked = link_unassigned_records(period, since=gap_start)

    return Response({
        "success": True,
        "active": period_row(period, counts=True),
        "previous": period_row(previous, counts=True) if previous else None,
        "linked": linked,
    })


@api_view(["POST"])
def unschedule_academic_period(request, period_id):
    """Cancel an automatic start. Changes no records, so no password is needed."""
    changed = AcademicPeriod.objects.filter(pk=period_id, scheduled=True).update(scheduled=False)
    if not changed:
        return failure("This period is not scheduled.", 409)
    return Response({"success": True, "period": period_row(AcademicPeriod.objects.get(pk=period_id))})


# =========================================================
# API: DELETE an unused academic period
# =========================================================
#
# POST {"email", "password", "confirm": true}
#
# Allowed only for an Upcoming or Archived period that is not active and has
# no linked scans, inspections or violations. Everything is checked again on
# the server inside one transaction; only the period's own row is removed.
#
# =========================================================

@api_view(["POST"])
def delete_academic_period(request, period_id):
    rejected = confirmed_admin(request)
    if rejected:
        return rejected
    rollover()
    with transaction.atomic():
        period = AcademicPeriod.objects.select_for_update().filter(pk=period_id).first()
        if not period:
            return failure("Academic period not found.", 404)
        allowed, reason = deletion_check(period)
        if not allowed:
            return failure(reason, 409)
        label, status_before = period.label, period.status
        try:
            period.delete()
        except ProtectedError:
            return failure("This period has records linked to it, so it cannot be deleted.", 409)
    logger.warning("Academic period deleted: %s (id %s, status %s) by %s",
                   label, period_id, status_before, str(request.data.get("email") or "").strip())
    return Response({"success": True, "deleted": {"id": period_id, "label": label}})


# =========================================================
# API: EDIT an academic period
# =========================================================
#
# POST {"academic_year", "semester", "start_date", "end_date"} (+ "email",
# "password", "confirm": true when editing the active period).
#
# - Upcoming, no records: every field may change.
# - Active, or any period with linked records: only the end date may change;
#   it must still cover the period's records and (if active) not be in the past,
#   so an edit can never end a semester early or orphan its records.
# - Archived: not editable.
# Records are never re-linked by an edit.
#
# =========================================================

@api_view(["POST"])
def edit_academic_period(request, period_id):
    rollover()
    period = AcademicPeriod.objects.filter(pk=period_id).first()
    if not period:
        return failure("Academic period not found.", 404)
    if period.is_active:
        rejected = confirmed_admin(request)
        if rejected:
            return rejected
    editable, fields, reason = edit_rules(period)
    if not editable:
        return failure(reason, 409)
    data = {name: request.data.get(name, getattr(period, name)) for name in
            ("academic_year", "semester", "start_date", "end_date")}
    for name in ("academic_year", "semester", "start_date"):
        if name not in fields:
            data[name] = getattr(period, name)
    data = {name: value.isoformat() if hasattr(value, "isoformat") else value for name, value in data.items()}
    try:
        cleaned = validate_period(data, instance=period)
    except PeriodValidationError as error:
        return failure(str(error), field=error.field)
    today = timezone.localdate()
    if period.is_active and cleaned["end_date"] < today:
        return failure("The active semester's end date cannot be in the past. To end it, activate the next "
                       "semester instead.", field="end_date")
    latest = [model.objects.filter(academic_period=period).aggregate(latest=Max(field))["latest"]
              for model, field in SCOPED_MODELS]
    latest = max((timezone.localtime(value).date() for value in latest if value), default=None)
    if latest and cleaned["end_date"] < latest:
        return failure(f"This period has records up to {latest.isoformat()}. The end date cannot be earlier.",
                       field="end_date")
    with transaction.atomic():
        current = AcademicPeriod.objects.select_for_update().get(pk=period.pk)
        for name, value in cleaned.items():
            setattr(current, name, value)
        try:
            current.save(update_fields=list(cleaned))
        except IntegrityError:
            return failure("This academic period already exists.", 409, "semester")
        linked = link_unassigned_records(current)
    return Response({"success": True, "period": period_row(current, counts=True), "linked": linked})
