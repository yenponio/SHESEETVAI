from django.urls import path

from .views import (
    StudentList,
    ArchiveStudent,
    StudentDetail,
    LoginView,
    BarcodeScanView,
    LatestScanView,
    receive_ai_result,
    change_osa_password,
    list_osa_accounts,
    confirm_entry,
    latest_pending_inspection,
    review_ai_inspection,
)

from .dashboard import dashboard_data
from .records import records_data, school_records
from .gate_views import gate_attempt_status
from .ui_data import audit_data, notification_data, system_status
from .lost_ids import lost_ids, lost_id_status, barcode_setting, rainy_setting, auto_pass_setting
from .dashboard_overview import dashboard_overview, report_download
from .attention import attention, current_period
from .services import services_status, start_email, start_gate
from .academic_periods import (academic_periods, activate_academic_period, delete_academic_period, edit_academic_period,
                               unschedule_academic_period)


urlpatterns = [
    path("<int:pk>/archive/", ArchiveStudent.as_view(), name="student-archive"),
    path("<int:pk>/", StudentDetail.as_view(), name="student-detail"),
    path("dashboard/overview/", dashboard_overview, name="dashboard-overview"),
    path("attention/", attention, name="attention"),
    path("services/", services_status, name="services-status"),
    path("services/gate/start/", start_gate, name="services-start-gate"),
    path("services/email/start/", start_email, name="services-start-email"),
    path("academic-periods/current/", current_period, name="academic-period-current"),
    path("reports/<str:kind>/", report_download, name="report-download"),
    path("lost-ids/", lost_ids, name="lost-ids"),
    path("lost-ids/<int:report_id>/status/", lost_id_status, name="lost-id-status"),
    path("settings/barcode/", barcode_setting, name="barcode-setting"),
    path("settings/rainy/", rainy_setting, name="rainy-setting"),
    path("settings/auto-pass/", auto_pass_setting, name="auto-pass-setting"),
    path("osa/change-password/", change_osa_password, name="osa-change-password"),
    path("osa/accounts/", list_osa_accounts, name="osa-accounts"),
    path("academic-periods/", academic_periods, name="academic-periods"),
    path("academic-periods/<int:period_id>/activate/", activate_academic_period, name="academic-period-activate"),
    path("academic-periods/<int:period_id>/unschedule/", unschedule_academic_period, name="academic-period-unschedule"),
    path("academic-periods/<int:period_id>/delete/", delete_academic_period, name="academic-period-delete"),
    path("academic-periods/<int:period_id>/edit/", edit_academic_period, name="academic-period-edit"),
    path("audit/", audit_data, name="audit-data"),
    path("notifications/", notification_data, name="notification-data"),
    path("system-status/", system_status, name="system-status"),
    path("gate/attempts/<int:attempt_id>/", gate_attempt_status, name="gate-attempt-status"),

    # =====================================================
    # STUDENTS
    # =====================================================

    path(
        "",
        StudentList.as_view(),
        name="student-list"
    ),


    # =====================================================
    # OSA LOGIN
    # =====================================================

    path(
        "login/",
        LoginView.as_view(),
        name="login"
    ),


    # =====================================================
    # DASHBOARD
    # =====================================================

    path(
        "dashboard/",
        dashboard_data,
        name="dashboard"
    ),


    # =====================================================
    # RECORDS
    # =====================================================

    path(
        "records/",
        records_data,
        name="records"
    ),

    path(
        "records/<str:school>/",
        school_records,
        name="school-records"
    ),


    # =====================================================
    # BARCODE SCANNER
    # =====================================================

    path(
        "scan/",
        BarcodeScanView.as_view(),
        name="barcode-scan"
    ),

    path(
        "scan/latest/",
        LatestScanView.as_view(),
        name="latest-scan"
    ),


    # =====================================================
    # AI RESULT
    # =====================================================
    #
    # camera_server.py sends the AI result + screenshot here
    #
    # =====================================================

    path(
        "ai-result/",
        receive_ai_result,
        name="ai-result"
    ),


    # =====================================================
    # OSA - GET PENDING AI VIOLATION
    # =====================================================
    #
    # ConfirmationPage.jsx will read this endpoint.
    #
    # =====================================================

    path(
        "ai-inspection/pending/",
        latest_pending_inspection,
        name="latest-pending-inspection"
    ),


    # =====================================================
    # OSA - YES / NO DECISION
    # =====================================================
    #
    # YES = real violation
    # NO  = false AI detection
    #
    # =====================================================

    path(
        "ai-inspection/review/",
        review_ai_inspection,
        name="review-ai-inspection"
    ),


    # =====================================================
    # ENTRY CONFIRMATION
    # =====================================================

    path(
        "confirm-entry/",
        confirm_entry,
        name="confirm-entry"
    ),

]