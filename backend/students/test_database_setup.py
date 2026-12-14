import csv
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from .models import OSAAccount, Student
from .osa_auth import is_hashed, verify_osa_account

API = "/api/students/"
ROWS = [
    ("10000001", "4800000000017", "Alda Reyes", "alda.reyes@example.test", "School of Business and Accountancy"),
    ("10000002", "0012345678905", "Niño Dela Peña", "nino.delapena@example.test", "School of Business and Accountancy"),
]


class SeedStudentsTests(TestCase):
    def seed(self, rows=ROWS, dry_run=False):
        folder = tempfile.mkdtemp()
        path = Path(folder) / "students.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["student_number", "barcode", "full_name", "email", "college"])
            writer.writerows(rows)
        out = StringIO()
        call_command("seed_students", file=str(path), dry_run=dry_run, stdout=out)
        return out.getvalue()

    def test_creates_exact_values_and_is_repeatable(self):
        self.assertIn("Created: 2", self.seed())
        self.assertIn("Already up to date: 2", self.seed())
        self.assertEqual(Student.objects.count(), 2)
        nino = Student.objects.get(student_number="10000002")
        self.assertEqual((nino.full_name, nino.barcode), ("Niño Dela Peña", "0012345678905"))

    def test_conflicts_are_reported_not_overwritten(self):
        Student.objects.create(student_number="10000001", barcode="4800000000017", full_name="Alda Reyes",
                               email="other@example.test", college="School of Business and Accountancy")
        Student.objects.create(student_number="99999999", barcode="0012345678905", full_name="Someone Else",
                               email="x@example.test", college="SOC")
        out = self.seed()
        self.assertIn("CONFLICTS (not changed): 2", out)
        self.assertEqual(Student.objects.get(student_number="10000001").email, "other@example.test")
        self.assertFalse(Student.objects.filter(student_number="10000002").exists())

    def test_dry_run_writes_nothing(self):
        self.assertIn("DRY RUN", self.seed(dry_run=True))
        self.assertFalse(Student.objects.exists())

    def test_barcode_scan_matches_exact_text_and_records_it(self):
        from unittest.mock import patch
        from .models import AccessAttempt
        self.seed()
        with patch("students.gate.bridge_running", return_value=True):
            from .models import GateController
            GateController.objects.update_or_create(pk=1, defaults={"enabled": True, "ready": True, "connected": True})
            response = self.client.post(f"{API}scan/", {"barcode": "0012345678905"}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["student"]["id"], "10000002")
        self.assertEqual(AccessAttempt.objects.get().barcode_scanned, "0012345678905")
        self.assertEqual(self.client.post(f"{API}scan/", {"barcode": "12345678905"},  # leading zeros matter
                                          content_type="application/json").status_code, 404)


class OsaPasswordTests(TestCase):
    def test_plain_text_password_is_upgraded_to_a_hash_on_login(self):
        OSAAccount.objects.create(email="osa@example.test", password="legacy-secret")
        response = self.client.post(f"{API}login/", {"email": "OSA@example.test", "password": "legacy-secret"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        stored = OSAAccount.objects.get().password
        self.assertTrue(is_hashed(stored))
        self.assertNotIn("legacy-secret", stored)
        self.assertIsNotNone(verify_osa_account("osa@example.test", "legacy-secret"))
        self.assertIsNone(verify_osa_account("osa@example.test", "wrong"))
        self.assertEqual(self.client.post(f"{API}login/", {"email": "osa@example.test", "password": "wrong"},
                                          content_type="application/json").status_code, 401)


class AccountRoleTests(TestCase):
    def test_login_reports_the_account_role(self):
        from .osa_auth import hash_password
        OSAAccount.objects.create(email="osa@example.test", password=hash_password("pass-1234"))
        OSAAccount.objects.create(email="guard@example.test", password=hash_password("pass-1234"), role="GUARD")
        login = lambda email: self.client.post(f"{API}login/", {"email": email, "password": "pass-1234"},
                                               content_type="application/json").json()
        self.assertEqual(login("osa@example.test")["role"], "OSA")
        self.assertEqual(login("guard@example.test")["role"], "GUARD")
