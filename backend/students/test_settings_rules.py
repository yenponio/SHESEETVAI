from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from .dress_rules import rainy_mode_active, split_excused
from .models import AccessAttempt, AIInspection, OSAAccount, Student, SystemSetting
from .osa_auth import hash_password, verify_osa_account

API = "/api/students/"


class RainyDayModeTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(student_number="R1", full_name="Rina Tan", email="r@example.test", college="SOC")

    def toggle(self, value):
        return self.client.post(f"{API}settings/rainy/", {"rainy_mode": value}, content_type="application/json").json()

    def ai_result(self, violations):
        attempt = AccessAttempt.objects.create(student=self.student)
        with patch("students.views.cancelled_attempt", return_value=False):
            response = self.client.post(f"{API}ai-result/", {"student_number": "R1", "attempt_id": attempt.pk,
                                                             "status": "VIOLATION", "violations": violations},
                                        content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        return AIInspection.objects.get(attempt=attempt)

    def test_toggle_is_saved_and_turns_off_after_midnight(self):
        self.assertTrue(self.toggle(True)["rainy_mode"])
        self.assertTrue(rainy_mode_active())
        with patch("django.utils.timezone.localdate", return_value=timezone.localdate() + timedelta(days=1)):
            self.assertFalse(rainy_mode_active())
            self.assertFalse(self.client.get(f"{API}settings/rainy/").json()["rainy_mode"])
        self.assertFalse(self.toggle(False)["rainy_mode"])
        self.assertIsNone(SystemSetting.current().rainy_mode_date)
        self.assertEqual(self.client.post(f"{API}settings/rainy/", {"rainy_mode": "yes"},
                                          content_type="application/json").status_code, 400)

    def test_footwear_is_excused_only_in_rainy_mode(self):
        self.assertEqual(split_excused(["Slippers detected", "Knees exposed"], True), (["Knees exposed"], ["Slippers detected"]))
        self.assertEqual(split_excused(["Slippers detected"], False), (["Slippers detected"], []))

    def test_ai_result_with_only_footwear_becomes_a_pass(self):
        self.toggle(True)
        only = self.ai_result(["Slippers detected"])
        self.assertEqual((only.ai_result, only.violations, only.excused_violations), ("PASS", [], ["Slippers detected"]))
        mixed = self.ai_result(["Slippers detected", "Shoulders exposed"])
        self.assertEqual((mixed.ai_result, mixed.violations), ("VIOLATION", ["Shoulders exposed"]))
        self.toggle(False)
        normal = self.ai_result(["Slippers detected"])
        self.assertEqual((normal.ai_result, normal.violations, normal.excused_violations), ("VIOLATION", ["Slippers detected"], []))


class ChangePasswordTests(TestCase):
    def setUp(self):
        OSAAccount.objects.create(email="osa@example.test", password=hash_password("old-password"))

    def change(self, current, new):
        return self.client.post(f"{API}osa/change-password/", {"email": "osa@example.test", "current_password": current,
                                                               "new_password": new}, content_type="application/json")

    def test_change_password(self):
        self.assertEqual(self.change("wrong", "new-password-1").status_code, 403)
        self.assertEqual(self.change("old-password", "short").json()["field"], "new_password")
        self.assertEqual(self.change("old-password", "old-password").status_code, 400)
        self.assertEqual(self.change("old-password", "new-password-1").status_code, 200)
        self.assertIsNone(verify_osa_account("osa@example.test", "old-password"))
        self.assertIsNotNone(verify_osa_account("osa@example.test", "new-password-1"))


class ResetOtherAccountTests(TestCase):
    def setUp(self):
        OSAAccount.objects.create(email="osa@example.test", password=hash_password("osa-password"))
        OSAAccount.objects.create(email="guard@example.test", password=hash_password("guard-password"), role="GUARD")

    def reset(self, email, password, target, new="brand-new-pass"):
        return self.client.post(f"{API}osa/change-password/", {"email": email, "current_password": password,
                                "target_email": target, "new_password": new}, content_type="application/json")

    def test_lists_accounts_without_passwords(self):
        rows = self.client.get(f"{API}osa/accounts/").json()["accounts"]
        self.assertEqual({(r["email"], r["role"]) for r in rows}, {("osa@example.test", "OSA"), ("guard@example.test", "GUARD")})
        self.assertNotIn("password", rows[0])

    def test_osa_resets_guard_password(self):
        self.assertEqual(self.reset("osa@example.test", "wrong", "guard@example.test").status_code, 403)
        self.assertEqual(self.reset("osa@example.test", "osa-password", "guard@example.test").status_code, 200)
        self.assertIsNotNone(verify_osa_account("guard@example.test", "brand-new-pass"))
        self.assertIsNotNone(verify_osa_account("osa@example.test", "osa-password"))

    def test_guard_cannot_reset_osa_password(self):
        response = self.reset("guard@example.test", "guard-password", "osa@example.test")
        self.assertEqual(response.status_code, 403)
        self.assertIsNotNone(verify_osa_account("osa@example.test", "osa-password"))
