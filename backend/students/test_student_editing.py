import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import AccessAttempt, GateController, GateCycle, Student, SystemSetting

API = "/api/students/"
# Smallest valid GIF, accepted by Pillow's image validation.
GIF = (b"GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff,\x00\x00\x00\x00"
       b"\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


class StudentEditingTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(
            student_number="2001", barcode="5550001", full_name="Existing Student",
            email="existing@example.test", college="School of Computing",
        )

    def add(self, **fields):
        data = {"student_number": "3001", "full_name": "New Student", "email": "new@example.test",
                "college": "School of Education", "barcode": "7770001", **fields}
        return self.client.post(API, data, content_type="application/json")

    def edit(self, pk=None, **fields):
        return self.client.patch(f"{API}{pk or self.student.pk}/", fields, content_type="application/json")

    def test_archive_preserves_history_and_blocks_lookup(self):
        from .models import OSAAccount
        from .osa_auth import hash_password
        OSAAccount.objects.create(email="osa@example.test", password=hash_password("correct horse"))
        attempt = AccessAttempt.objects.create(student=self.student)
        path = f"{API}{self.student.pk}/archive/"
        confirm = lambda password: self.client.post(path, {"email": "osa@example.test", "password": password,
                                                           "confirm": True}, content_type="application/json")
        self.assertEqual(self.client.post(path, {"confirm_student_number": "2001"}).status_code, 400)  # old flow refused
        self.assertEqual(confirm("wrong").status_code, 403)
        self.assertEqual(self.client.get(API).json()[0]["student_number"], "2001")  # nothing removed yet
        self.assertEqual(confirm("correct horse").status_code, 200)
        self.assertEqual(confirm("correct horse").status_code, 404)  # already removed
        self.assertEqual(self.client.get(API).json(), [])
        self.assertEqual(self.client.post(API + "scan/", {"barcode": "5550001"}).status_code, 404)
        self.assertEqual(AccessAttempt.objects.get(pk=attempt.pk).student_id, self.student.pk)

    def test_optional_fields_and_separate_photos(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            response = self.client.post(API, {
                "student_number": "3001", "full_name": "Test Student", "email": "test@example.test",
                "college": "Test school", "barcode": "0012345", "course": "Computing",
                "year_level": "2", "student_status": "Enrolled",
                "profile_picture": SimpleUploadedFile("portrait.gif", GIF, "image/gif"),
                "id_front": SimpleUploadedFile("card.gif", GIF, "image/gif"),
            })
            self.assertEqual(response.status_code, 201, response.content)
            row = response.json()
            self.assertTrue(row["date_registered"])
            self.assertIn("/students/profiles/", row["profile_picture"])
            self.assertIn("/students/id_front/", row["id_front"])
            student = Student.objects.get(pk=row["id"])
            self.assertEqual(student.display_photo.read(), GIF)
            student.display_photo.close()
            self.assertEqual(self.edit(student.pk, course="Arts").json()["course"], "Arts")
            student.refresh_from_db()
            self.assertEqual(student.barcode, "0012345")

    def test_add_student(self):
        response = self.add()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["student_number"], "3001")
        self.assertEqual(response.json()["offense_counts"]["total_minor_offenses"], 0)
        self.assertEqual(Student.objects.get(student_number="3001").barcode, "7770001")

    def test_add_without_barcode_stores_null(self):
        self.assertEqual(self.add(barcode="").status_code, 201)
        self.assertEqual(self.add(student_number="3002", barcode="").status_code, 201)
        self.assertEqual(Student.objects.filter(barcode__isnull=True).count(), 2)

    def test_duplicates_are_rejected_with_clear_message(self):
        response = self.add(student_number="2001")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "student_number")
        self.assertIn("already has this student ID", response.json()["message"])
        response = self.add(barcode="5550001")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "barcode")
        self.assertEqual(Student.objects.count(), 1)

    def test_required_fields_and_formats(self):
        for fields, field in (({"full_name": "  "}, "full_name"), ({"college": ""}, "college"),
                              ({"email": "not-an-email"}, "email"), ({"barcode": "12-AB"}, "barcode"),
                              ({"student_number": ""}, "student_number")):
            response = self.add(**fields)
            self.assertEqual(response.status_code, 400, fields)
            self.assertEqual(response.json()["field"], field)
        self.assertEqual(Student.objects.count(), 1)

    def test_edit_info_keeps_unsent_fields(self):
        response = self.edit(full_name="Renamed Student", email="renamed@example.test")
        self.assertEqual(response.status_code, 200, response.content)
        self.student.refresh_from_db()
        self.assertEqual(self.student.full_name, "Renamed Student")
        self.assertEqual(self.student.barcode, "5550001")
        self.assertEqual(self.student.college, "School of Computing")

    def test_edit_keeps_history_linked(self):
        attempt = AccessAttempt.objects.create(student=self.student)
        self.assertEqual(self.edit(student_number="2002").status_code, 200)
        attempt.refresh_from_db()
        self.assertEqual(attempt.student.student_number, "2002")

    def test_edit_can_keep_own_number_and_barcode(self):
        self.assertEqual(self.edit(student_number="2001", barcode="5550001").status_code, 200)

    def test_barcode_edit_rejected_while_barcodes_disabled(self):
        SystemSetting.objects.filter(pk=1).update(barcode_enabled=False)
        response = self.edit(barcode="9999")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "barcode")
        # Other fields can still be edited; the hidden barcode is untouched.
        self.assertEqual(self.edit(full_name="Still Editable").status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.barcode, "5550001")

    def test_student_number_locked_during_active_gate_cycle(self):
        attempt = AccessAttempt.objects.create(student=self.student)
        cycle = GateCycle.objects.create(attempt=attempt)
        GateController.objects.filter(pk=1).update(active_cycle=cycle)
        response = self.edit(student_number="2099")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "student_number")
        self.assertEqual(self.edit(email="ok@example.test").status_code, 200)

    def test_delete_is_not_allowed(self):
        self.assertEqual(self.client.delete(f"{API}{self.student.pk}/").status_code, 405)
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())

    def test_unknown_student(self):
        self.assertEqual(self.edit(pk=99999, full_name="X").status_code, 404)


class StudentPhotoTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.student = Student.objects.create(student_number="4001", full_name="Photo Student",
                                              email="photo@example.test", college="School of Computing")

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def test_upload_id_photo_with_multipart_edit(self):
        photo = SimpleUploadedFile("id.gif", GIF, content_type="image/gif")
        response = self.client.generic("PATCH", f"{API}{self.student.pk}/",
                                       *self._multipart({"full_name": "Photo Student"}, photo))
        self.assertEqual(response.status_code, 200, response.content)
        self.student.refresh_from_db()
        self.assertTrue(self.student.id_front.name.startswith("students/id_front/"))
        self.assertIn("/media/students/id_front/", response.json()["id_front"])

    def test_non_image_upload_is_rejected(self):
        bad = SimpleUploadedFile("id.gif", b"not an image", content_type="image/gif")
        response = self.client.generic("PATCH", f"{API}{self.student.pk}/", *self._multipart({}, bad))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "id_front")

    @staticmethod
    def _multipart(fields, photo):
        from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
        return encode_multipart(BOUNDARY, {**fields, "id_front": photo}), MULTIPART_CONTENT
