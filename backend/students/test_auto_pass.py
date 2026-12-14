from unittest.mock import patch

from django.test import TestCase

from .gate import claim_open, queue_attempt
from .models import AIInspection, GateController, GateCycle, Student, SystemSetting

API = "/api/students/"


@patch("students.gate.bridge_running", return_value=True)
class AutoOpenOnPassTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(student_number="P1", full_name="Pia Lee", email="p@example.test", college="SOC")
        GateController.objects.update_or_create(pk=1, defaults={"enabled": True, "ready": True, "connected": True,
                                                                "bridge_id": "bridge-1", "process_id": 1})

    def scan_and_report(self, status, violations=()):
        attempt, _ = queue_attempt(self.student)
        response = self.client.post(f"{API}ai-result/", {"student_number": "P1", "attempt_id": attempt.pk,
                                                         "status": status, "violations": list(violations)},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        return attempt, AIInspection.objects.get(attempt=attempt), response.json()

    def test_ai_pass_opens_the_gate_without_osa(self, running):
        attempt, inspection, body = self.scan_and_report("PASS")
        self.assertTrue(body["auto_opened"])
        self.assertEqual(inspection.confirmation_status, "REJECTED")
        self.assertEqual(GateCycle.objects.get(pk=attempt.pk).phase, "QUEUED")
        self.assertEqual(claim_open("bridge-1"), attempt.pk)  # the bridge may now send OPEN
        self.assertFalse(self.client.get(f"{API}ai-inspection/pending/").json().get("inspection"))

    def test_violation_still_goes_to_osa(self, running):
        attempt, inspection, body = self.scan_and_report("VIOLATION", ["Knees exposed"])
        self.assertFalse(body["auto_opened"])
        self.assertEqual((inspection.confirmation_status, GateCycle.objects.get(pk=attempt.pk).phase), ("PENDING", "WAITING_OSA"))
        self.assertIsNone(claim_open("bridge-1"))

    def test_switch_off_sends_passes_to_osa(self, running):
        SystemSetting.objects.update_or_create(pk=1, defaults={"auto_open_on_pass": False})
        attempt, inspection, body = self.scan_and_report("PASS")
        self.assertFalse(body["auto_opened"])
        self.assertEqual(inspection.confirmation_status, "PENDING")
        self.assertEqual(self.client.post(f"{API}settings/auto-pass/", {"auto_open_on_pass": True},
                                          content_type="application/json").json()["auto_open_on_pass"], True)

    def test_gate_offline_leaves_pass_for_osa(self, running):
        attempt, _ = queue_attempt(self.student)
        running.return_value = False
        response = self.client.post(f"{API}ai-result/", {"student_number": "P1", "attempt_id": attempt.pk, "status": "PASS"},
                                    content_type="application/json")
        self.assertFalse(response.json()["auto_opened"])
        self.assertEqual(AIInspection.objects.get(attempt=attempt).confirmation_status, "PENDING")
