import re
from unittest.mock import patch
from datetime import timedelta

from django.test import TestCase
from reportlab import rl_config
from django.utils import timezone

from .models import AccessAttempt, AIInspection, GateCycle, Student, ViolationReport

API = "/api/students/"


class DashboardOverviewTests(TestCase):
    def setUp(self):
        self.red = Student.objects.create(student_number="R1", full_name="=Red Student", email="r@example.test", college="SOC")
        self.yellow = Student.objects.create(student_number="Y1", full_name="Suñga Yellow", email="y@example.test", college="School of Education")
        self.green = Student.objects.create(student_number="G1", full_name="Green Student", email="g@example.test", college="SOC")
        for _ in range(3):
            ViolationReport.objects.create(student=self.red, violation_type="Shoulders exposed, Knees exposed", confirmed_entry=True)
        ViolationReport.objects.create(student=self.yellow, violation_type="Knees exposed", confirmed_entry=True)
        # Not official: never counted.
        ViolationReport.objects.create(student=self.green, violation_type="Midriff exposed", confirmed_entry=False)
        old = ViolationReport.objects.create(student=self.yellow, violation_type="Midriff exposed", confirmed_entry=True)
        ViolationReport.objects.filter(pk=old.pk).update(report_time=timezone.now() - timedelta(days=400))

        statuses = [("PASS", "REJECTED"), ("VIOLATION", "CONFIRMED_ALLOW"), ("VIOLATION", "CONFIRMED_DENY"), ("VIOLATION", "PENDING")]
        outcomes = ["ENTERED", "ENTERED", "DENIED", "WALKED_AWAY"]
        for (ai, status), outcome in zip(statuses, outcomes):
            attempt = AccessAttempt.objects.create(student=self.green, entered=outcome == "ENTERED")
            GateCycle.objects.create(attempt=attempt, phase="CLOSED", outcome=outcome)
            AIInspection.objects.create(student=self.green, attempt=attempt, ai_result=ai, confirmation_status=status)

    def get(self, query="period=today"):
        response = self.client.get(f"{API}dashboard/overview/?{query}")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_students_and_violation_totals_use_official_reports(self):
        data = self.get("period=all")
        self.assertEqual(data["students"], {"total": 3, "compliant": 0, "with_violations": 2, "at_major_threshold": 1})
        self.assertEqual(data["violations"]["all_time_minor"], 5)
        self.assertEqual(data["violations"]["all_time_major_equivalents"], 1)
        self.assertEqual(data["violations"]["period_total"], 5)

    def test_compliant_students_count_latest_review_once(self):
        for status in ("REJECTED", "REJECTED", "PENDING"):
            attempt = AccessAttempt.objects.create(student=self.green)
            AIInspection.objects.create(student=self.green, attempt=attempt, ai_result="PASS",
                                        confirmation_status=status)
        self.assertEqual(self.get()["students"]["compliant"], 1)

    def test_period_filter_excludes_older_records(self):
        today = self.get()
        self.assertEqual(today["violations"]["period_total"], 4)
        self.assertEqual(today["violations"]["all_time_minor"], 5)

    def test_violation_types_are_split_and_ranked(self):
        types = self.get()["violations"]["top_types"]
        self.assertEqual(types[0], {"type": "Knees exposed", "count": 4, "share": 57.1})
        self.assertEqual(types[1]["type"], "Shoulders exposed")
        self.assertNotIn("Midriff exposed", [item["type"] for item in types])

    def test_gate_and_compliance_counts(self):
        data = self.get()
        self.assertEqual(data["gate"], {"scans": 4, "entered": 2, "denied": 1, "not_entered": 1, "in_progress": 0})
        compliance = data["compliance"]
        self.assertEqual((compliance["compliant"], compliance["non_compliant"], compliance["pending"]), (1, 2, 1))
        # Pending is excluded from the rate rather than counted as compliant.
        self.assertEqual(compliance["rate"], 33.3)
        self.assertEqual((compliance["ai_pass"], compliance["ai_violation"]), (1, 3))

    def test_no_reviewed_inspections_gives_no_rate(self):
        AIInspection.objects.all().delete()
        self.assertIsNone(self.get()["compliance"]["rate"])

    def test_custom_range_and_validation(self):
        today = timezone.localdate().isoformat()
        self.assertEqual(self.get(f"start={today}&end={today}")["period"]["key"], "custom")
        for query in ("period=year", "start=2026-13-01", "start=2026-05-02&end=2026-05-01"):
            self.assertEqual(self.client.get(f"{API}dashboard/overview/?{query}").status_code, 400)

    def test_read_only(self):
        self.assertEqual(self.client.post(f"{API}dashboard/overview/").status_code, 405)


class ReportPdfTests(DashboardOverviewTests):
    """All four Reports-page reports are genuine PDFs (no CSV)."""

    def setUp(self):
        super().setUp()
        # Uncompressed, standard-font PDFs so tests can read the text; real downloads stay compressed.
        for patcher in (patch.object(rl_config, "pageCompression", 0),
                        patch("students.report_pdf._fonts", return_value=("Helvetica", "Helvetica-Bold"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def pdf(self, kind="violations", query="period=all"):
        response = self.client.get(f"{API}reports/{kind}/?{query}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        body = response.content
        self.assertTrue(body.startswith(b"%PDF-"), body[:20])
        self.assertIn(b"%%EOF", body[-1024:])
        return response, body

    @staticmethod
    def pages(body):
        return len(re.findall(rb"/Type /Page[^s]", body))

    def test_all_four_reports_are_pdfs_with_dated_filenames(self):
        names = {"violations": "Violation_Summary", "students": "Student_Violations",
                 "gate": "Entry_Gate_Activity", "compliance": "Dress_Code_Compliance"}
        for kind, title in names.items():
            response, body = self.pdf(kind, "start=2026-11-01&end=2026-11-28")
            self.assertIn(f'filename="SHESEETVAI_{title}_2026-11-01_to_2026-11-28.pdf"', response["Content-Disposition"])
            self.assertNotIn(b"text/csv", body)
            response, _ = self.pdf(kind)
            self.assertIn(f"SHESEETVAI_{title}_All_Time.pdf", response["Content-Disposition"])

    def test_violation_summary_content(self):
        _, body = self.pdf()
        self.assertIn(b"Violation Summary Report", body)
        self.assertIn(b"Knees exposed", body)
        self.assertIn(b"=Red Student", body)
        self.assertIn(b"Official violation records", body)
        self.assertIn(b"Date issued:", body)
        self.assertNotIn(b"Date generated", body)
        self.assertIn(b"MediaBox [ 0 0 595.2756 841.8898 ]", body)  # A4 portrait

    def test_student_report_lists_only_students_with_violations_and_flags_threshold(self):
        _, body = self.pdf("students")
        self.assertIn(b"Student Violations Report", body)
        self.assertIn(b"=Red Student", body)
        self.assertIn(b"Major \\(3", body)  # status of a student with 3+ minor violations
        self.assertIn(b"Minor \\(below", body)
        self.assertIn(b"Su\\361ga Yellow", body)  # "ñ" as a PDF octal escape
        self.assertNotIn(b"Green Student", body)

    def test_gate_and_compliance_reports_contain_records(self):
        _, gate = self.pdf("gate")
        self.assertIn(b"Entry & Gate Activity Report", gate)
        self.assertEqual(gate.count(b"Green Student"), 4)
        self.assertIn(b"Denied by OSA", gate)
        _, compliance = self.pdf("compliance")
        self.assertIn(b"Dress-Code Compliance Report", compliance)
        self.assertIn(b"33.3%", compliance)
        for label in (b"Non-compliant", b"Pending review"):
            self.assertIn(label, compliance)

    def test_long_reports_paginate(self):
        _, short = self.pdf()
        self.assertLessEqual(self.pages(short), 3)
        for index in range(80):
            ViolationReport.objects.create(student=self.yellow, violation_type=f"Knees exposed, long description {index} " * 3,
                                           confirmed_entry=True)
        _, long = self.pdf()
        self.assertGreater(self.pages(long), self.pages(short))

    def test_empty_period_produces_valid_pdf_with_clear_message(self):
        query = "start=2001-01-01&end=2001-01-31"
        for kind, message in (("violations", b"No official violation records were found within the selected date range."),
                              ("students", b"No students had official violation records within the selected date range."),
                              ("gate", b"No ID scans were found within the selected date range."),
                              ("compliance", b"No AI inspections were found within the selected date range.")):
            _, body = self.pdf(kind, query)
            self.assertEqual(self.pages(body), 1)
            self.assertIn(message, body)

    def test_unknown_report_and_bad_range(self):
        self.assertEqual(self.client.get(f"{API}reports/everything/").status_code, 404)
        self.assertEqual(self.client.get(f"{API}reports/gate/?start=bad").status_code, 400)
