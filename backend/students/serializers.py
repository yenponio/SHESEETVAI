from django.utils import timezone
from rest_framework import serializers
from .models import GateController, Student, SystemSetting
from .offenses import offense_counts

MAX_ID_PHOTO_BYTES = 5 * 1024 * 1024


class StudentSerializer(serializers.ModelSerializer):
    offense_counts = serializers.SerializerMethodField()
    lost_id = serializers.SerializerMethodField()

    def get_offense_counts(self, student):
        return offense_counts(student.pk)

    def get_lost_id(self, student):
        # Open lost-ID report, if any; closed reports are history only.
        report = student.lost_id_reports.filter(status="LOST").first()
        if not report:
            return None
        return {"id": report.pk, "status": report.status,
                "reported_at": report.reported_at.isoformat()}

    def to_representation(self, student):
        data = super().to_representation(student)
        enabled = self.context.get("barcode_enabled")
        if enabled is None:
            enabled = SystemSetting.current().barcode_enabled
        data["barcode_hidden"] = not enabled
        if not enabled:
            # The stored value is untouched; it is only withheld from the API.
            data["barcode"] = None
        return data

    class Meta:
        model = Student
        fields = "__all__"


class StudentWriteSerializer(serializers.ModelSerializer):
    """Add / edit student information from the OSA workspace.

    Only identity fields are writable. Offense history, scans, lost-ID reports
    and gate state are never changed here.
    """

    class Meta:
        model = Student
        fields = ["student_number", "barcode", "full_name", "email", "college", "department", "id_front", "id_back",
                  "course", "year_level", "student_status", "date_registered", "profile_picture"]
        extra_kwargs = {
            # Uniqueness is checked in validate_student_number() with a clearer message.
            "student_number": {"validators": [], "error_messages": {"blank": "Student ID number is required."}},
            "full_name": {"error_messages": {"blank": "Full name is required."}},
            "email": {"error_messages": {"blank": "Email is required.", "invalid": "Enter a valid email address."}},
            "college": {"error_messages": {"blank": "School is required."}},
            # Uniqueness of a nullable barcode is checked in validate().
            "barcode": {"required": False, "allow_null": True, "allow_blank": True, "validators": []},
            "id_front": {"required": False, "allow_null": True},
            "id_back": {"required": False, "allow_null": True},
        }

    def validate_student_number(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Student ID number is required.")
        clash = Student.objects.filter(student_number=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("Another student already has this student ID number.")
        return value

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name is required.")
        return value

    def validate_college(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("School is required.")
        return value

    def validate_barcode(self, value):
        if value is None or not str(value).strip():
            return None
        value = str(value).strip()
        # The kiosk scanner handler keeps digits only, so other characters could never match.
        if not value.isdigit():
            raise serializers.ValidationError("Barcode must contain digits only.")
        return value

    def create(self, validated_data):
        validated_data.setdefault("date_registered", timezone.localdate())
        return super().create(validated_data)

    def validate_profile_picture(self, image):
        if image and image.size > MAX_ID_PHOTO_BYTES:
            raise serializers.ValidationError("Profile picture must be 5 MB or smaller.")
        return image

    def validate_id_back(self, image):
        if image and image.size > MAX_ID_PHOTO_BYTES:
            raise serializers.ValidationError("ID photo must be 5 MB or smaller.")
        return image

    def validate_id_front(self, image):
        if image and image.size > MAX_ID_PHOTO_BYTES:
            raise serializers.ValidationError("ID photo must be 5 MB or smaller.")
        return image

    def validate(self, attrs):
        if "barcode" in attrs:
            if not self.context.get("barcode_enabled", True):
                raise serializers.ValidationError(
                    {"barcode": "Barcodes cannot be changed while student ID barcodes are disabled."})
            barcode = attrs["barcode"]
            if barcode:
                clash = Student.objects.filter(barcode=barcode)
                if self.instance:
                    clash = clash.exclude(pk=self.instance.pk)
                if clash.exists():
                    raise serializers.ValidationError({"barcode": "Another student already has this barcode."})
        if (self.instance and "student_number" in attrs
                and attrs["student_number"] != self.instance.student_number
                and GateController.objects.filter(pk=1, active_cycle__attempt__student=self.instance).exists()):
            # The camera service reports AI results by student number for the active scan.
            raise serializers.ValidationError(
                {"student_number": "This student is currently at the gate. Change the student ID number after the gate cycle finishes."})
        return attrs
