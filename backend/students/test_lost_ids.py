from unittest.mock import patch

from django.test import TestCase

from .models import AccessAttempt, GateController, GateCycle, LostIDReport, Student, SystemSetting

API = "/api/students/"


class LostIDTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(
            student_number="LOST-1", barcode="111222333", full_name="Lost Student",
            email="lost@example.test", college="School of Computing",
        )

    def report(self, **extra):
        return self.client.post(f"{API}lost-ids/", {"student_number": "LOST-1", **extra},
                                content_type="application/json")

    def test_report_links_existing_student_without_duplicating_it(self):
        response = self.report(notes="Lost near the library")
        self.assertEqual(response.status_code, 201, response.content)
        row = response.json()["report"]
        self.assertEqual(row["student_number"], "LOST-1")
        self.assertEqual(row["name"], "Lost Student")
        self.assertEqual(row["college"], "School of Computing")
        self.assertEqual(row["status"], "LOST")
        self.assertEqual(Student.objects.count(), 1)

    def test_only_one_open_report_per_student(self):
        self.assertEqual(self.report().status_code, 201)
        self.assertEqual(self.report().status_code, 409)
        self.assertEqual(LostIDReport.objects.count(), 1)

    def test_unknown_student_and_missing_number_are_rejected(self):
        self.assertEqual(self.client.post(f"{API}lost-ids/", {"student_number": "NOPE"},
                                          content_type="application/json").status_code, 404)
        self.assertEqual(self.client.post(f"{API}lost-ids/", {}, content_type="application/json").status_code, 400)
        self.assertFalse(LostIDReport.objects.exists())

    def test_list_filters_and_counts_real_rows(self):
        report_id = self.report().json()["report"]["id"]
        data = self.client.get(f"{API}lost-ids/?status=LOST").json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["results"][0]["id"], report_id)
        self.assertEqual(data["counts"], {"LOST": 1, "REPLACED": 0, "RESOLVED": 0})
        self.assertEqual(self.client.get(f"{API}lost-ids/?status=REPLACED").json()["total"], 0)
        self.assertEqual(self.client.get(f"{API}lost-ids/?status=BOGUS").status_code, 400)

    def test_close_report_then_student_can_report_again(self):
        report_id = self.report().json()["report"]["id"]
        response = self.client.post(f"{API}lost-ids/{report_id}/status/", {"status": "REPLACED"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["report"]["status"], "REPLACED")
        self.assertIsNotNone(response.json()["report"]["resolved_at"])
        # Closed reports cannot be changed again.
        self.assertEqual(self.client.post(f"{API}lost-ids/{report_id}/status/", {"status": "RESOLVED"},
                                          content_type="application/json").status_code, 409)
        self.assertEqual(self.report().status_code, 201)
        self.assertEqual(LostIDReport.objects.count(), 2)

    def test_invalid_close_status_is_rejected(self):
        report_id = self.report().json()["report"]["id"]
        for value in ("LOST", "", "DELETED"):
            self.assertEqual(self.client.post(f"{API}lost-ids/{report_id}/status/", {"status": value},
                                              content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(f"{API}lost-ids/9999/status/", {"status": "RESOLVED"},
                                          content_type="application/json").status_code, 404)

    def scan(self):
        controller = GateController.objects.get(pk=1)
        controller.enabled = controller.ready = controller.connected = True
        controller.active_cycle = None
        controller.save()
        with patch("students.gate.bridge_running", return_value=True):
            return self.client.post(f"{API}scan/", {"barcode": "111222333"})

    def test_lost_id_scan_is_blocked_without_reserving_gate(self):
        self.report()
        response = self.scan()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "ID_REPORTED_LOST")
        self.assertFalse(AccessAttempt.objects.exists())
        self.assertFalse(GateCycle.objects.exists())
        self.assertIsNone(GateController.objects.get(pk=1).active_cycle_id)

    def test_found_or_replaced_id_is_unblocked(self):
        for closed in ("RESOLVED", "REPLACED"):
            AccessAttempt.objects.all().delete()
            report_id = self.report().json()["report"]["id"]
            self.assertEqual(self.scan().status_code, 403)
            self.client.post(f"{API}lost-ids/{report_id}/status/", {"status": closed},
                             content_type="application/json")
            response = self.scan()
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(AccessAttempt.objects.count(), 1)

    def test_student_api_exposes_open_report(self):
        self.report()
        row = self.client.get(API).json()[0]
        self.assertEqual(row["lost_id"]["status"], "LOST")


class BarcodeSettingTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(
            student_number="BAR-1", barcode="999000111", full_name="Barcode Student",
            email="bar@example.test", college="School of Computing",
        )

    def set_enabled(self, value):
        return self.client.post(f"{API}settings/barcode/", {"barcode_enabled": value},
                                content_type="application/json")

    def test_migration_seeds_enabled_setting(self):
        self.assertTrue(SystemSetting.objects.get(pk=1).barcode_enabled)
        self.assertTrue(self.client.get(f"{API}settings/barcode/").json()["barcode_enabled"])

    def test_toggle_persists(self):
        self.assertFalse(self.set_enabled(False).json()["barcode_enabled"])
        self.assertFalse(SystemSetting.objects.get(pk=1).barcode_enabled)
        self.assertFalse(self.client.get(f"{API}settings/barcode/").json()["barcode_enabled"])
        self.assertTrue(self.set_enabled(True).json()["barcode_enabled"])
        self.assertTrue(SystemSetting.objects.get(pk=1).barcode_enabled)

    def test_non_boolean_values_are_rejected(self):
        for value in ("false", 0, None, "yes"):
            self.assertEqual(self.set_enabled(value).status_code, 400)
        self.assertTrue(SystemSetting.objects.get(pk=1).barcode_enabled)

    def test_disabled_barcode_hides_value_but_keeps_it_stored(self):
        self.set_enabled(False)
        row = self.client.get(API).json()[0]
        self.assertIsNone(row["barcode"])
        self.assertTrue(row["barcode_hidden"])
        self.assertEqual(Student.objects.get(pk=self.student.pk).barcode, "999000111")
        self.set_enabled(True)
        row = self.client.get(API).json()[0]
        self.assertEqual(row["barcode"], "999000111")
        self.assertFalse(row["barcode_hidden"])

    def test_disabled_barcode_scan_is_rejected_without_reserving_gate(self):
        self.set_enabled(False)
        response = self.client.post(f"{API}scan/", {"barcode": "999000111"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "BARCODE_DISABLED")
        self.assertFalse(AccessAttempt.objects.exists())
        self.assertFalse(GateCycle.objects.exists())
        self.assertIsNone(GateController.objects.get(pk=1).active_cycle_id)

    def test_enabled_barcode_scan_still_reaches_existing_gate_logic(self):
        controller = GateController.objects.get(pk=1)
        controller.enabled = controller.ready = controller.connected = True
        controller.save()
        with patch("students.gate.bridge_running", return_value=True):
            response = self.client.post(f"{API}scan/", {"barcode": "999000111"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["student"]["id"], "BAR-1")
        self.assertEqual(AccessAttempt.objects.count(), 1)

    def test_system_status_reports_setting_and_open_lost_ids(self):
        self.set_enabled(False)
        LostIDReport.objects.create(student=self.student)
        with patch("students.ui_data.bridge_running", return_value=False):
            data = self.client.get(f"{API}system-status/").json()
        self.assertFalse(data["barcode_enabled"])
        self.assertEqual(data["lost_ids_open"], 1)
