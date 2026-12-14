from django.contrib import admin
from .models import (
    Student,
    Violation,
    OSAAccount,
    AccessAttempt,
    EntryLog,
    ViolationReport,
    LostIDReport,
    SystemSetting,
)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
        "student_number",
        "full_name",
        "email",
        "college",
    )

    search_fields = (
        "student_number",
        "full_name",
        "email",
    )


@admin.register(Violation)
class ViolationAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "violation_type",
        "status",
        "detected_at",
    )

    list_filter = (
        "status",
        "detected_at",
    )

    search_fields = (
        "student__full_name",
        "student__student_number",
        "violation_type",
    )


@admin.register(OSAAccount)
class OSAAccountAdmin(admin.ModelAdmin):
    # Passwords are stored as hashes and never listed. Typing a new password in
    # the form stores its hash.
    list_display = (
        "email",
        "role",
    )

    search_fields = (
        "email",
    )

    def save_model(self, request, obj, form, change):
        from .osa_auth import hash_password, is_hashed
        if obj.password and not is_hashed(obj.password):
            obj.password = hash_password(obj.password)
        super().save_model(request, obj, form, change)

@admin.register(AccessAttempt)
class AccessAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "scan_time",
        "has_violation",
        "gate_opened",
        "entered",
    )

    list_filter = (
        "has_violation",
        "gate_opened",
        "entered",
        "scan_time",
    )

    search_fields = (
        "student__full_name",
        "student__student_number",
    )


@admin.register(EntryLog)
class EntryLogAdmin(admin.ModelAdmin):
    list_display = (
        "attempt",
        "entry_time",
        "status",
    )

    list_filter = (
        "status",
        "entry_time",
    )

@admin.register(ViolationReport)
class ViolationReportAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "violation_type",
        "confirmed_entry",
        "sent_to_osa",
        "report_time",
    )

    list_filter = (
        "confirmed_entry",
        "sent_to_osa",
        "report_time",
    )

    search_fields = (
        "student__full_name",
        "student__student_number",
        "violation_type",
    )

@admin.register(LostIDReport)
class LostIDReportAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "status",
        "reported_at",
        "resolved_at",
    )

    list_filter = (
        "status",
        "reported_at",
    )

    search_fields = (
        "student__full_name",
        "student__student_number",
    )

    raw_id_fields = (
        "student",
    )


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "barcode_enabled",
        "updated_at",
    )

    # Single settings row (pk=1), created by migration 0014.
    def has_add_permission(self, request):
        return not SystemSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
