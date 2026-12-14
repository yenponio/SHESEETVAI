from unittest.mock import patch

from django.test import TestCase

API = "/api/students/services/"
ONE = [{"device": "COM5", "description": "Arduino Uno (COM5)", "arduino": True},
       {"device": "COM3", "description": "Standard Serial over Bluetooth link (COM3)", "arduino": False}]


@patch("students.services._open_window")
class StartServicesTests(TestCase):
    def post(self, path, remote="127.0.0.1", **body):
        return self.client.post(f"{API}{path}", body, content_type="application/json", REMOTE_ADDR=remote)

    def gate(self, **body):
        return self.post("gate/start/", **{"port": "COM5", "motors_closed": True, "serial_monitor_closed": True, **body})

    def test_gate_starts_with_port_and_safety_checks_without_password(self, opened):
        with patch("students.services._serial_ports", return_value=ONE):
            self.assertEqual(self.post("gate/start/", port="COM5", motors_closed=True).json()["field"], "safety")
            self.assertEqual(self.post("gate/start/", motors_closed=True, serial_monitor_closed=True).json()["field"], "port")
            self.assertEqual(self.gate(port="COM9").json()["field"], "port")
            opened.assert_not_called()
            response = self.gate()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(opened.call_args.args[1], ["gate_bridge", "--port", "COM5", "--closed-reference"])

    def test_gate_is_not_started_twice(self, opened):
        with patch("students.services._serial_ports", return_value=ONE), \
                patch("students.services._gate_running", return_value=(True, True)):
            self.assertEqual(self.gate().status_code, 409)
        opened.assert_not_called()

    def test_email_sender_starts_immediately_once(self, opened):
        with patch("students.services._email_sender_running", return_value=False):
            self.assertEqual(self.post("email/start/").status_code, 200)
        self.assertEqual(opened.call_args.args[1], ["send_violation_emails", "--watch"])
        with patch("students.services._email_sender_running", return_value=True):
            self.assertEqual(self.post("email/start/").status_code, 409)

    def test_requests_from_other_computers_are_refused(self, opened):
        with patch("students.services._serial_ports", return_value=ONE):
            self.assertEqual(self.gate(remote="192.168.1.20").status_code, 403)
        self.assertEqual(self.post("email/start/", remote="192.168.1.20").status_code, 403)
        opened.assert_not_called()
