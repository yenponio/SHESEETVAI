from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from .models import (AcademicPeriod, AccessAttempt, AIInspection, OSAAccount, Student, Violation,
                     ViolationReport)
from .offenses import offense_counts

API = "/api/students/"
PERIODS = f"{API}academic-periods/"


class PeriodTestBase(TestCase):
    """Shared setup and helpers; holds no tests of its own."""

    def setUp(self):
        OSAAccount.objects.create(email="osa@example.test", password="secret")
        self.student = Student.objects.create(student_number="S1", full_name="Sam Student",
                                              email="s@example.test", college="SOC")
        self.today = timezone.localdate()

    # ---------- helpers ----------
    def create(self, year="2026-2027", semester="FIRST", start=None, end=None, expect=201):
        start = start or self.today - timedelta(days=10)
        end = end or self.today + timedelta(days=100)
        response = self.client.post(PERIODS, {"academic_year": year, "semester": semester,
                                              "start_date": start.isoformat(), "end_date": end.isoformat()},
                                    content_type="application/json")
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()

    def activate(self, period_id, password="secret", confirm=True, expect=200, mode="now"):
        response = self.client.post(f"{PERIODS}{period_id}/activate/",
                                    {"email": "osa@example.test", "password": password, "confirm": confirm, "mode": mode},
                                    content_type="application/json")
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()

    def official(self, **extra):
        return ViolationReport.objects.create(student=self.student, violation_type="Knees exposed",
                                              confirmed_entry=True, **extra)

    def old_semester_and_new(self):
        """An active first semester with one violation, then a second semester activated by hand."""
        first, second = self.two_periods()
        self.activate(first["id"])
        old = self.official()
        self.activate(second["id"])
        return first, second, old

    def two_periods(self):
        first = self.create(start=self.today - timedelta(days=30), end=self.today + timedelta(days=30))["period"]
        second = self.create(semester="SECOND", start=self.today + timedelta(days=40),
                             end=self.today + timedelta(days=150))["period"]
        return first, second

    def on(self, day):
        """Pretend today is `day` (the semester calendar runs on the local date)."""
        return patch("django.utils.timezone.localdate", return_value=day)


class AcademicPeriodTests(PeriodTestBase):
    # ---------- create / validate ----------
    def test_create_is_upcoming_and_does_not_change_active(self):
        period = self.create()["period"]
        self.assertEqual(period["status"], "UPCOMING")
        self.assertEqual(period["label"], "1st Semester, A.Y. 2026–2027")
        self.assertIsNone(self.client.get(PERIODS).json()["active"])

    def test_duplicate_period_is_rejected(self):
        self.create()
        data = self.create(start=self.today + timedelta(days=200), end=self.today + timedelta(days=300), expect=400)
        self.assertEqual(data["field"], "semester")
        self.assertIn("already exists", data["message"])

    def test_invalid_input_is_rejected(self):
        for year, start, end, field in (
            ("2026-2028", self.today, self.today + timedelta(days=9), "academic_year"),
            ("26-27", self.today, self.today + timedelta(days=9), "academic_year"),
            ("2026-2027", self.today, self.today, "end_date"),
            ("2026-2027", self.today, self.today - timedelta(days=1), "end_date"),
            ("2026-2027", self.today, self.today + timedelta(days=400), "end_date"),
        ):
            data = self.create(year=year, start=start, end=end, expect=400)
            self.assertEqual(data["field"], field, (year, start, end))
        response = self.client.post(PERIODS, {"academic_year": "2026-2027", "semester": "WINTER",
                                              "start_date": "2026-13-01", "end_date": "x"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AcademicPeriod.objects.exists())

    def test_overlapping_dates_are_rejected(self):
        self.create(start=date(2026, 8, 1), end=date(2026, 12, 15))
        data = self.create(semester="SECOND", start=date(2026, 12, 1), end=date(2027, 5, 1), expect=400)
        self.assertIn("overlap", data["message"])

    def test_database_allows_only_one_active_period(self):
        AcademicPeriod.objects.create(academic_year="2026-2027", semester="FIRST", start_date=date(2026, 8, 1),
                                      end_date=date(2026, 12, 1), is_active=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AcademicPeriod.objects.create(academic_year="2026-2027", semester="SECOND", start_date=date(2027, 1, 1),
                                          end_date=date(2027, 5, 1), is_active=True)

    # ---------- activation security ----------
    def test_activation_requires_confirmation_and_correct_password(self):
        period = self.create()["period"]
        self.activate(period["id"], confirm=False, expect=400)
        self.assertEqual(self.activate(period["id"], password="wrong", expect=403)["field"], "password")
        self.assertIsNone(AcademicPeriod.objects.get(pk=period["id"]).activated_at)
        self.assertEqual(self.activate(period["id"])["active"]["status"], "ACTIVE")
        self.activate(period["id"], expect=409)  # already active

    def test_switching_archives_previous_and_keeps_one_active(self):
        first, second, _ = self.old_semester_and_new()
        statuses = {row["id"]: row["status"] for row in self.client.get(PERIODS).json()["periods"]}
        self.assertEqual(statuses, {first["id"]: "ARCHIVED", second["id"]: "ACTIVE"})
        self.assertEqual(AcademicPeriod.objects.filter(is_active=True).count(), 1)

    # ---------- tagging and fresh start ----------
    def test_new_records_join_the_active_period_and_inherit_parent(self):
        period = self.create()["period"]
        self.activate(period["id"])
        attempt = AccessAttempt.objects.create(student=self.student)
        inspection = AIInspection.objects.create(student=self.student, attempt=attempt)
        report = self.official(inspection=inspection)
        violation = Violation.objects.create(student=self.student, inspection=inspection, violation_type="Knees exposed")
        for record in (attempt, inspection, report, violation):
            record.refresh_from_db()
            self.assertEqual(record.academic_period_id, period["id"], type(record).__name__)

    def test_record_started_in_old_semester_stays_there_after_switch(self):
        first, second = self.two_periods()
        self.activate(first["id"])
        attempt = AccessAttempt.objects.create(student=self.student)
        inspection = AIInspection.objects.create(student=self.student, attempt=attempt)
        self.activate(second["id"])
        report = self.official(inspection=inspection)  # same gate cycle, finished after the switch
        self.assertEqual(report.academic_period_id, first["id"])

    def test_new_semester_starts_fresh_without_deleting_history(self):
        first, second, old = self.old_semester_and_new()
        self.assertTrue(ViolationReport.objects.filter(pk=old.pk, academic_period_id=first["id"]).exists())
        self.assertEqual(offense_counts(self.student.pk)["total_minor_offenses"], 0)
        current = self.client.get(f"{API}records/").json()
        self.assertEqual((current["total"], current["academic_period"]["id"]), (0, second["id"]))
        history = self.client.get(f"{API}records/?academic_period={first['id']}").json()
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["records"][0]["total_minor_offenses"], 1)
        self.official()
        self.assertEqual(offense_counts(self.student.pk)["total_minor_offenses"], 1)
        self.assertEqual(ViolationReport.objects.count(), 2)  # nothing was removed

    def test_dashboard_audit_and_reports_follow_selected_period(self):
        first, second, _ = self.old_semester_and_new()
        AccessAttempt.objects.create(student=self.student)
        overview = self.client.get(f"{API}dashboard/overview/?period=all").json()
        self.assertEqual((overview["violations"]["all_time_minor"], overview["gate"]["scans"]), (0, 1))
        old = self.client.get(f"{API}dashboard/overview/?period=all&academic_period={first['id']}").json()
        self.assertEqual((old["violations"]["all_time_minor"], old["gate"]["scans"]), (1, 0))
        self.assertEqual(self.client.get(f"{API}audit/").json()["total"], 1)
        self.assertEqual(self.client.get(f"{API}audit/?academic_period={first['id']}").json()["total"], 0)
        pdf = self.client.get(f"{API}reports/violations/?period=all&academic_period={first['id']}")
        self.assertEqual((pdf.status_code, pdf["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(self.client.get(f"{API}records/?academic_period=999").status_code, 400)
        self.assertEqual(self.client.get(f"{API}records/?academic_period=abc").status_code, 400)

    # ---------- pre-existing records ----------
    def test_existing_records_are_linked_by_date_and_never_moved(self):
        inside = self.official()
        outside = self.official()
        ViolationReport.objects.filter(pk=outside.pk).update(report_time=timezone.now() - timedelta(days=500))
        period = self.create()["period"]  # covers today
        inside.refresh_from_db(); outside.refresh_from_db()
        self.assertEqual(inside.academic_period_id, period["id"])
        self.assertIsNone(outside.academic_period_id)
        earlier = self.client.get(f"{API}records/?academic_period=none").json()
        self.assertEqual([row["id"] for row in earlier["records"]], [outside.pk])
        self.assertEqual(self.client.get(PERIODS).json()["unassigned"]["violations"], 1)

    def test_without_any_period_everything_behaves_as_before(self):
        self.official()
        self.assertEqual(self.client.get(f"{API}records/").json()["total"], 1)
        self.assertIsNone(self.client.get(f"{API}records/").json()["academic_period"])
        self.assertEqual(offense_counts(self.student.pk)["total_minor_offenses"], 1)

    def test_students_and_lost_ids_are_not_semester_scoped(self):
        self.old_semester_and_new()
        self.assertEqual(self.client.get(API).status_code, 200)
        self.assertTrue(Student.objects.filter(pk=self.student.pk, archived_at__isnull=True).exists())


class AutomaticTransitionTests(PeriodTestBase):
    """End-of-semester rollover, simulated by moving the local date forward."""

    def test_scheduled_semester_starts_automatically_when_the_active_one_ends(self):
        first, second = self.two_periods()
        self.activate(first["id"])
        old = self.official()
        self.activate(second["id"], mode="schedule", password="wrong", expect=403)
        scheduled = self.activate(second["id"], mode="schedule")["scheduled"]
        self.assertTrue(scheduled["scheduled"])
        self.assertEqual(scheduled["status"], "UPCOMING")
        with self.on(self.today + timedelta(days=30)):  # last day of the first semester
            self.assertEqual(self.client.get(PERIODS).json()["active"]["id"], first["id"])
        with self.on(self.today + timedelta(days=31)):  # the day after it ends
            data = self.client.get(PERIODS).json()
            self.assertEqual(data["active"]["id"], second["id"])
            statuses = {row["id"]: row["status"] for row in data["periods"]}
            self.assertEqual(statuses[first["id"]], "ARCHIVED")
            self.assertIsNone(data["scheduled"])
            self.assertEqual(offense_counts(self.student.pk)["total_minor_offenses"], 0)
            self.assertEqual(self.client.get(f"{API}records/").json()["total"], 0)
            new = self.official()
            self.assertEqual(new.academic_period_id, second["id"])
            history = self.client.get(f"{API}records/?academic_period={first['id']}").json()
            self.assertEqual([row["id"] for row in history["records"]], [old.pk])
            self.assertEqual(AcademicPeriod.objects.filter(is_active=True).count(), 1)
        self.assertEqual(ViolationReport.objects.count(), 2)

    def test_transition_runs_once(self):
        from .academic_periods import rollover
        first, second = self.two_periods()
        self.activate(first["id"])
        self.activate(second["id"], mode="schedule")
        later = self.today + timedelta(days=31)
        self.assertEqual([action for action, _ in rollover(later)], ["archived", "activated"])
        self.assertEqual(rollover(later), [])
        out = StringIO()
        with self.on(later):
            call_command("academic_period_rollover", stdout=out)
        self.assertIn("No semester transition was due", out.getvalue())
        self.assertEqual(AcademicPeriod.objects.filter(is_active=True).count(), 1)

    def test_without_a_schedule_the_semester_is_archived_and_views_start_fresh(self):
        first, second = self.two_periods()
        self.activate(first["id"])
        old = self.official()
        with self.on(self.today + timedelta(days=35)):
            data = self.client.get(PERIODS).json()
            self.assertIsNone(data["active"])
            self.assertIsNotNone(data["between_semesters"])
            self.assertEqual(AcademicPeriod.objects.get(pk=first["id"]).status, "ARCHIVED")
            self.assertEqual(self.client.get(f"{API}records/").json()["total"], 0)  # no carry-over
            during_break = self.official()
            self.assertIsNone(during_break.academic_period_id)
            current = self.client.get(f"{API}records/").json()
            self.assertEqual(([row["id"] for row in current["records"]], current["academic_period"]["status"]),
                             ([during_break.pk], "GAP"))
            self.assertEqual(offense_counts(self.student.pk)["total_minor_offenses"], 1)
            # Activating the next semester takes in the break-time record, never the old semester's.
            self.activate(second["id"])
            during_break.refresh_from_db(); old.refresh_from_db()
            self.assertEqual((during_break.academic_period_id, old.academic_period_id), (second["id"], first["id"]))

    def test_ended_periods_cannot_be_activated_or_scheduled(self):
        past = self.create(start=self.today - timedelta(days=200), end=self.today - timedelta(days=50))["period"]
        self.assertIn("already ended", self.activate(past["id"], expect=409)["message"])
        self.activate(past["id"], mode="schedule", expect=409)

    def test_schedule_can_be_cancelled_and_only_one_is_kept(self):
        first, second = self.two_periods()
        third = self.create(semester="SUMMER", start=self.today + timedelta(days=160),
                            end=self.today + timedelta(days=200))["period"]
        self.activate(first["id"])
        self.activate(second["id"], mode="schedule")
        self.activate(third["id"], mode="schedule")
        self.assertEqual(list(AcademicPeriod.objects.filter(scheduled=True).values_list("pk", flat=True)), [third["id"]])
        self.assertEqual(self.client.post(f"{PERIODS}{third['id']}/unschedule/").status_code, 200)
        self.assertFalse(AcademicPeriod.objects.filter(scheduled=True).exists())


class DeletePeriodTests(PeriodTestBase):
    def delete(self, period_id, password="secret", expect=200):
        response = self.client.post(f"{PERIODS}{period_id}/delete/",
                                    {"email": "osa@example.test", "password": password, "confirm": True},
                                    content_type="application/json")
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()

    def row(self, period_id):
        return next(row for row in self.client.get(PERIODS).json()["periods"] if row["id"] == period_id)

    def test_unused_upcoming_period_can_be_deleted_with_password(self):
        period = self.create()["period"]
        self.assertTrue(self.row(period["id"])["deletable"])
        self.delete(period["id"], password="wrong", expect=403)
        self.assertTrue(AcademicPeriod.objects.filter(pk=period["id"]).exists())
        self.assertEqual(self.delete(period["id"])["deleted"]["id"], period["id"])
        self.assertFalse(AcademicPeriod.objects.filter(pk=period["id"]).exists())

    def test_active_period_is_never_deleted(self):
        period = self.create()["period"]
        self.activate(period["id"])
        self.assertFalse(self.row(period["id"])["deletable"])
        self.assertIn("active", self.delete(period["id"], expect=409)["message"])

    def test_periods_with_records_are_kept(self):
        first, second, old = self.old_semester_and_new()  # first is archived with one violation
        self.assertFalse(self.row(first["id"])["deletable"])
        self.assertIn("historical records", self.delete(first["id"], expect=409)["message"])
        upcoming = self.create(semester="SUMMER", start=self.today + timedelta(days=160),
                               end=self.today + timedelta(days=200))["period"]
        AccessAttempt.objects.filter(pk=AccessAttempt.objects.create(student=self.student).pk).update(
            academic_period_id=upcoming["id"])
        self.assertIn("already has records", self.delete(upcoming["id"], expect=409)["message"])
        self.assertTrue(ViolationReport.objects.filter(pk=old.pk, academic_period_id=first["id"]).exists())
        self.assertEqual(AcademicPeriod.objects.count(), 3)

    def test_archived_period_without_records_can_be_deleted(self):
        first, second = self.two_periods()
        self.activate(first["id"])
        self.activate(second["id"])  # first is archived, never used
        self.assertEqual(self.row(first["id"])["status"], "ARCHIVED")
        self.delete(first["id"])
        self.assertFalse(AcademicPeriod.objects.filter(pk=first["id"]).exists())
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())

    def test_database_refuses_to_cascade_into_records(self):
        from django.db.models.deletion import ProtectedError
        period = self.create()["period"]
        self.activate(period["id"])
        self.official()
        with self.assertRaises(ProtectedError):
            AcademicPeriod.objects.get(pk=period["id"]).delete()


class EditPeriodTests(PeriodTestBase):
    def edit(self, period_id, expect=200, password=None, **fields):
        body = dict(fields)
        if password:
            body.update(email="osa@example.test", password=password, confirm=True)
        response = self.client.post(f"{PERIODS}{period_id}/edit/", body, content_type="application/json")
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()

    def test_upcoming_period_without_records_is_fully_editable(self):
        period = self.create()["period"]
        new_start, new_end = self.today + timedelta(days=200), self.today + timedelta(days=300)
        data = self.edit(period["id"], academic_year="2027-2028", semester="SECOND",
                         start_date=new_start.isoformat(), end_date=new_end.isoformat())["period"]
        self.assertEqual((data["academic_year"], data["semester"], data["start_date"]),
                         ("2027-2028", "SECOND", new_start.isoformat()))

    def test_edit_rejects_duplicates_overlaps_and_bad_dates(self):
        first, second = self.two_periods()
        self.assertEqual(self.edit(second["id"], expect=400, semester="FIRST")["field"], "semester")
        self.assertIn("overlap", self.edit(second["id"], expect=400,
                                           start_date=(self.today + timedelta(days=20)).isoformat())["message"])
        self.assertEqual(self.edit(second["id"], expect=400, end_date=second["start_date"])["field"], "end_date")

    def test_active_period_only_end_date_with_password(self):
        period = self.create()["period"]
        self.activate(period["id"])
        later = (self.today + timedelta(days=120)).isoformat()
        self.edit(period["id"], expect=400, end_date=later)  # no password
        self.edit(period["id"], expect=403, end_date=later, password="wrong")
        data = self.edit(period["id"], end_date=later, password="secret", semester="SUMMER",
                         academic_year="2030-2031")["period"]
        self.assertEqual((data["end_date"], data["semester"], data["academic_year"]), (later, "FIRST", "2026-2027"))
        past = (self.today - timedelta(days=1)).isoformat()
        self.assertIn("cannot be in the past", self.edit(period["id"], expect=400, end_date=past, password="secret")["message"])

    def test_archived_period_is_not_editable(self):
        first, second, _ = self.old_semester_and_new()
        self.assertIn("Archived", self.edit(first["id"], expect=409, end_date=first["end_date"])["message"])
