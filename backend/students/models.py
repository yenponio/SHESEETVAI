from django.db import models


# ==========================================================
# ACADEMIC PERIOD (academic year + semester)
# ==========================================================
#
# Semester-specific records (scans, AI inspections, official
# violations) point at the period that was active when they were
# created. Changing the active period never deletes or moves
# records: older periods simply become archived history.
#
# Status: Active (is_active), Archived (was active before),
# Upcoming (configured but never activated). An Upcoming period can be
# "scheduled" (admin-confirmed) to start automatically when the active
# semester ends; see academic_periods.rollover().
#
# ==========================================================

class AcademicPeriod(models.Model):
    SEMESTER_CHOICES = [
        ("FIRST", "1st Semester"),
        ("SECOND", "2nd Semester"),
        ("SUMMER", "Summer"),
    ]

    academic_year = models.CharField(max_length=9, help_text="For example 2026-2027.")
    semester = models.CharField(max_length=6, choices=SEMESTER_CHOICES)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False, editable=False)
    scheduled = models.BooleanField(default=False, editable=False,
                                    help_text="Starts automatically when the active semester ends.")
    activated_at = models.DateTimeField(null=True, blank=True, editable=False)
    archived_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        ordering = ["-start_date", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "semester"], name="unique_academic_period"),
            models.UniqueConstraint(fields=["is_active"], condition=models.Q(is_active=True),
                                    name="one_active_academic_period"),
            models.UniqueConstraint(fields=["scheduled"], condition=models.Q(scheduled=True),
                                    name="one_scheduled_academic_period"),
            models.CheckConstraint(condition=models.Q(start_date__lt=models.F("end_date")),
                                   name="academic_period_start_before_end"),
        ]

    @property
    def status(self):
        if self.is_active:
            return "ACTIVE"
        return "ARCHIVED" if self.activated_at else "UPCOMING"

    @property
    def label(self):
        return f"{self.get_semester_display()}, S.Y. {self.academic_year.replace('-', '–')}"

    def __str__(self):
        return self.label


# ==========================================================
# STUDENT
# ==========================================================

class Student(models.Model):
    student_number = models.CharField(
        max_length=20,
        unique=True
    )

    barcode = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True
    )

    full_name = models.CharField(
        max_length=150
    )

    email = models.EmailField()

    college = models.CharField(
        max_length=150
    )

    department = models.CharField(max_length=150, blank=True)
    course = models.CharField(max_length=150, blank=True)
    year_level = models.CharField(max_length=40, blank=True)
    student_status = models.CharField(max_length=50, blank=True)
    date_registered = models.DateField(blank=True, null=True)
    profile_picture = models.ImageField(upload_to="students/profiles/", blank=True, null=True)
    archived_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Rows created before these columns existed keep NULL here.
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    @property
    def display_photo(self):
        return self.profile_picture or self.id_front

    id_front = models.ImageField(
        upload_to="students/id_front/",
        blank=True,
        null=True
    )

    id_back = models.ImageField(
        upload_to="students/id_back/",
        blank=True,
        null=True
    )

    def __str__(self):
        return (
            f"{self.student_number} - "
            f"{self.full_name}"
        )


# ==========================================================
# CONFIRMED VIOLATION
# ==========================================================

class Violation(models.Model):
    # Semester this record belongs to (set automatically; see academic_periods.py).
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.PROTECT, null=True, blank=True,
        related_name="+", db_index=True,
    )

    inspection = models.ForeignKey(
        "AIInspection", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="confirmed_violations",
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="violations"
    )

    violation_type = models.CharField(
        max_length=200
    )

    status = models.CharField(
        max_length=20,
        default="Unread"
    )

    detected_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return (
            f"{self.student.full_name} - "
            f"{self.violation_type}"
        )


# ==========================================================
# OSA ACCOUNT
# ==========================================================

class OSAAccount(models.Model):
    email = models.EmailField(
        unique=True
    )

    # Stored as a Django password hash (see osa_auth.py), never as plain text.
    password = models.CharField(
        max_length=128
    )

    # OSA staff use the full workspace; guards only see the gate review page.
    ROLE_CHOICES = [("OSA", "OSA staff"), ("GUARD", "Guard")]
    role = models.CharField(max_length=5, choices=ROLE_CHOICES, default="OSA")

    def __str__(self):
        return self.email


# ==========================================================
# ACCESS ATTEMPT
# ==========================================================

class AccessAttempt(models.Model):
    # Semester this record belongs to (set automatically; see academic_periods.py).
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.PROTECT, null=True, blank=True,
        related_name="+", db_index=True,
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE
    )

    scan_time = models.DateTimeField(
        auto_now_add=True
    )

    # Exact barcode text read by the scanner (kept as a string, leading zeros included).
    barcode_scanned = models.CharField(max_length=50, blank=True)

    has_violation = models.BooleanField(
        default=False
    )

    violation_type = models.CharField(
        max_length=100,
        blank=True
    )

    gate_opened = models.BooleanField(
        default=False
    )

    entered = models.BooleanField(
        default=False
    )

    processed = models.BooleanField(
        default=False
    )

    def __str__(self):
        return (
            f"{self.student} - "
            f"{self.scan_time}"
        )


# ==========================================================
# ENTRY LOG
# ==========================================================

class EntryLog(models.Model):
    attempt = models.OneToOneField(
        AccessAttempt,
        on_delete=models.CASCADE
    )

    entry_time = models.DateTimeField(
        auto_now_add=True
    )

    status = models.CharField(
        max_length=50,
        default="Access Granted"
    )

    def __str__(self):
        return (
            f"{self.attempt.student.full_name} - "
            f"{self.status}"
        )


# ==========================================================
# OLD / GENERAL VIOLATION REPORT
# ==========================================================

class ViolationReport(models.Model):
    # Semester this record belongs to (set automatically; see academic_periods.py).
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.PROTECT, null=True, blank=True,
        related_name="+", db_index=True,
    )

    inspection = models.ForeignKey(
        "AIInspection", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="violation_reports",
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE
    )

    violation_type = models.CharField(
        max_length=100
    )

    report_time = models.DateTimeField(
        auto_now_add=True
    )

    confirmed_entry = models.BooleanField(
        default=False
    )

    sent_to_osa = models.BooleanField(
        default=False
    )

    def __str__(self):
        return (
            f"{self.student} - "
            f"{self.violation_type}"
        )


# ==========================================================
# AI INSPECTION
# ==========================================================
#
# This stores a suspected violation detected by the AI.
#
# It is NOT considered a confirmed violation yet.
#
# Flow:
#
# AI detects violation
#       â†“
# screenshot + violations saved here
#       â†“
# OSA sees it
#       â†“
# OSA presses YES or NO
#
# ==========================================================

class AIInspection(models.Model):
    # Semester this record belongs to (set automatically; see academic_periods.py).
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.PROTECT, null=True, blank=True,
        related_name="+", db_index=True,
    )


    STATUS_CHOICES = [
        ("CONFIRMED_ALLOW", "Confirmed Violation - Allow Entry"),
        ("CONFIRMED_DENY", "Confirmed Violation - Deny Entry"),
        (
            "PENDING",
            "Pending Confirmation"
        ),
        (
            "CONFIRMED",
            "Confirmed Violation (Historical)"
        ),
        (
            "REJECTED",
            "False Detection"
        ),
    ]


    # ======================================================
    # STUDENT
    # ======================================================

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="ai_inspections"
    )


    # ======================================================
    # ACCESS ATTEMPT
    # ======================================================

    attempt = models.ForeignKey(
        AccessAttempt,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="ai_inspections"
    )


    # ======================================================
    # AI RESULT
    # ======================================================

    ai_result = models.CharField(
        max_length=20,
        default="VIOLATION"
    )


    # ======================================================
    # VIOLATIONS
    # ======================================================
    #
    # Example:
    #
    # [
    #   "Shoulders exposed",
    #   "Knees exposed"
    # ]
    #
    # ======================================================

    violations = models.JSONField(
        default=list,
        blank=True
    )


    # ======================================================
    # SCREENSHOT
    # ======================================================

    screenshot = models.ImageField(
        upload_to="ai_inspections/",
        blank=True,
        null=True
    )


    # ======================================================
    # CONFIRMATION STATUS
    # ======================================================

    confirmation_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PENDING"
    )


    # ======================================================
    # DATE AI DETECTED IT
    # ======================================================

    detected_at = models.DateTimeField(
        auto_now_add=True
    )


    # ======================================================
    # DATE OSA CONFIRMED / REJECTED
    # ======================================================

    reviewed_at = models.DateTimeField(
        blank=True,
        null=True
    )

    # OSA account that recorded the decision, and optional remarks.
    reviewed_by = models.ForeignKey(
        "OSAAccount", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="reviewed_inspections",
    )
    remarks = models.CharField(max_length=500, blank=True)

    # Items the AI reported but a relaxed rule excused (e.g. footwear in Rainy Day Mode).
    excused_violations = models.JSONField(default=list, blank=True)

    # ======================================================
    # FINAL VIOLATION ALREADY SAVED
    # ======================================================

    recorded = models.BooleanField(
        default=False
    )

    def __str__(self):

        return (
            f"{self.student.student_number} - "
            f"{self.confirmation_status}"
        )


# USB gate integration: no new calendar timestamp fields.
class GateCycle(models.Model):
    attempt = models.OneToOneField(
        AccessAttempt, on_delete=models.CASCADE, primary_key=True,
        related_name="gate_cycle",
    )
    phase = models.CharField(max_length=20, default="WAITING_OSA")
    outcome = models.CharField(max_length=20, default="PENDING")
    bridge_id = models.CharField(max_length=64, blank=True)
    message = models.CharField(max_length=160, blank=True)


class GateController(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    enabled = models.BooleanField(default=False)
    connected = models.BooleanField(default=False)
    ready = models.BooleanField(default=False)
    active_cycle = models.OneToOneField(
        GateCycle, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    bridge_id = models.CharField(max_length=64, blank=True)
    process_id = models.PositiveIntegerField(default=0)
    revision = models.PositiveBigIntegerField(default=0)


class GateEvent(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    cycle = models.ForeignKey(GateCycle, on_delete=models.CASCADE)
    event = models.CharField(max_length=32)


class ViolationEmail(models.Model):
    """Durable delivery queue; existing violation and inspection models stay intact."""
    report = models.OneToOneField(ViolationReport, on_delete=models.CASCADE,
                                  related_name="email_notification")
    inspection = models.ForeignKey(AIInspection, on_delete=models.SET_NULL,
                                   null=True, related_name="email_notifications")
    status = models.CharField(max_length=12, default="PENDING", db_index=True,
                              choices=[(value, value.title()) for value in
                                       ("PENDING", "SENDING", "SENT", "SKIPPED", "FAILED")])
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=200, blank=True)


# ==========================================================
# LOST STUDENT ID
# ==========================================================
#
# One row per report, linked to the existing Student record.
# A student can have at most one open (LOST) report at a time;
# closed reports remain as history.
#
# ==========================================================

class LostIDReport(models.Model):
    STATUS_CHOICES = [
        ("LOST", "Lost"),
        ("REPLACED", "Replaced"),
        ("RESOLVED", "Resolved (found)"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE,
                                related_name="lost_id_reports")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES,
                              default="LOST", db_index=True)
    notes = models.CharField(max_length=200, blank=True)
    reported_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-reported_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["student"], condition=models.Q(status="LOST"),
                name="one_open_lost_id_report_per_student",
            ),
        ]

    def __str__(self):
        return f"{self.student.student_number} - {self.get_status_display()}"


# ==========================================================
# SYSTEM SETTINGS (singleton row, pk=1)
# ==========================================================

class SystemSetting(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    barcode_enabled = models.BooleanField(
        default=True,
        help_text="Allow student ID barcodes to be displayed and used for scanning.",
    )
    # When the AI passes a student, open the gate without waiting for OSA.
    auto_open_on_pass = models.BooleanField(default=True)
    # Rainy Day Mode is on only while this equals today's local date (off at midnight).
    rainy_mode_date = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def current(cls):
        setting, _ = cls.objects.get_or_create(pk=1)
        return setting

    def __str__(self):
        return "System settings"
