from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from .models import (AcademicPeriod, AccessAttempt, AIInspection, GateController, LostIDReport, Student,
                     ViolationEmail, ViolationReport)

URL = "/api/students/attention/"


class AttentionPanelTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(student_number="A1", full_name="Ana Cruz", email="a@example.test", college="SOC")

    def items(self):
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 200)
        return {item["key"]: item for item in response.json()["items"]}

    def report(self, days_ago=0, student=None):
        report = ViolationReport.objects.create(student=student or self.student, violation_type="Knees exposed",
                                                confirmed_entry=True)
        ViolationReport.objects.filter(pk=report.pk).update(report_time=timezone.now() - timedelta(days=days_ago))
        return report

    def test_nothing_to_flag_except_setup_items(self):
        with patch("students.attention.bridge_running", return_value=True):
            GateController.objects.update_or_create(pk=1, defaults={"enabled": True, "ready": True, "connected": True})
            self.assertEqual(set(self.items()), {"no_semester"})

    def test_pending_reviews_and_gate_offline_are_high(self):
        attempt = AccessAttempt.objects.create(student=self.student)
        AIInspection.objects.create(student=self.student, attempt=attempt)
        items = self.items()
        self.assertEqual((items["pending_reviews"]["count"], items["pending_reviews"]["level"]), (1, "high"))
        self.assertEqual(items["gate_offline"]["level"], "high")
        self.assertEqual(self.client.get(URL).json()["items"][0]["level"], "high")  # high items first

    def test_just_reached_major_threshold(self):
        for days in (20, 10, 2):  # third violation 2 days ago -> just reached
            self.report(days)
        other = Student.objects.create(student_number="B1", full_name="Ben Lim", email="b@example.test", college="SOC")
        for days in (30, 20, 15):  # reached long ago -> not flagged
            self.report(days, other)
        item = self.items()["major_threshold"]
        self.assertEqual([row["student_number"] for row in item["students"]], ["A1"])
        self.assertEqual(item["students"][0]["major_equivalents"], 1)

    def test_archived_students_are_not_flagged(self):
        for days in (3, 2, 1):
            self.report(days)
        Student.objects.filter(pk=self.student.pk).update(archived_at=timezone.now())
        self.assertNotIn("major_threshold", self.items())

    def test_undelivered_emails_and_lost_ids(self):
        ViolationEmail.objects.create(report=self.report(), status="FAILED")
        stuck = ViolationEmail.objects.create(report=self.report(), status="PENDING")
        ViolationEmail.objects.filter(pk=stuck.pk).update(created_at=timezone.now() - timedelta(hours=1))
        LostIDReport.objects.create(student=self.student)
        items = self.items()
        self.assertEqual((items["failed_emails"]["count"], items["stuck_emails"]["count"], items["lost_ids"]["count"]), (1, 1, 1))

    def test_semester_ending_soon_without_schedule(self):
        today = timezone.localdate()
        AcademicPeriod.objects.create(academic_year="2026-2027", semester="FIRST", start_date=today - timedelta(days=100),
                                      end_date=today + timedelta(days=5), is_active=True, activated_at=timezone.now())
        items = self.items()
        self.assertIn("semester_ending", items)
        self.assertNotIn("no_semester", items)
        chip = self.client.get("/api/students/academic-periods/current/").json()["period"]
        self.assertEqual((chip["state"], chip["days_left"]), ("active", 5))
