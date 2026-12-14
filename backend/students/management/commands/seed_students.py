"""Load the student roster from a CSV file. Repeatable and duplicate-safe.

    venv\\Scripts\\python.exe manage.py seed_students            (uses data/students.csv)
    venv\\Scripts\\python.exe manage.py seed_students --dry-run  (report only, change nothing)

Columns: student_number, barcode, full_name, email, college (department optional).
For each row:
- no student with that number or barcode -> created;
- same student already stored with identical values -> left unchanged;
- stored student has an empty field -> that field is filled in;
- stored student has a DIFFERENT non-empty value -> reported as a conflict and
  NOT overwritten (fix it on the Students page if the file is right);
- the barcode belongs to another student, or appears twice in the file ->
  reported, nothing is written for that row.
An archived (removed) student is reported, never silently restored.
Barcodes and student numbers are kept exactly as text (leading zeros included).
Nothing is ever deleted.
"""
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from students.models import Student

FIELDS = ("barcode", "full_name", "email", "college", "department")
REQUIRED = ("student_number", "barcode", "full_name", "email", "college")


class Command(BaseCommand):
    help = "Create or complete student records from a CSV file without duplicates or overwrites."

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(Path(settings.BASE_DIR) / "data" / "students.csv"))
        parser.add_argument("--dry-run", action="store_true", help="Report what would change; write nothing.")

    def handle(self, *args, file, dry_run, **options):
        path = Path(file)
        if not path.exists():
            raise CommandError(f"Student file not found: {path}")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            raise CommandError("The student file has no rows.")
        missing = [name for name in REQUIRED if name not in rows[0]]
        if missing:
            raise CommandError(f"Missing column(s): {', '.join(missing)}")

        summary = {"created": [], "unchanged": [], "updated": [], "conflicts": [], "skipped": []}
        seen_numbers, seen_barcodes = set(), set()
        with transaction.atomic():
            for line, row in enumerate(rows, 2):
                data = {key: str(row.get(key) or "").strip() for key in REQUIRED + ("department",)}
                label = f"line {line}: {data['full_name']} ({data['student_number']})"
                if any(not data[key] for key in REQUIRED):
                    summary["skipped"].append(f"{label} - a required value is empty")
                    continue
                if data["student_number"] in seen_numbers or data["barcode"] in seen_barcodes:
                    summary["skipped"].append(f"{label} - student number or barcode repeated in the file")
                    continue
                seen_numbers.add(data["student_number"])
                seen_barcodes.add(data["barcode"])

                student = Student.objects.filter(student_number=data["student_number"]).first()
                holder = Student.objects.filter(barcode=data["barcode"]).exclude(
                    pk=student.pk if student else None).first()
                if holder:
                    summary["conflicts"].append(
                        f"{label} - barcode {data['barcode']} already belongs to {holder.full_name} ({holder.student_number})")
                    continue
                if not student:
                    Student.objects.create(date_registered=timezone.localdate(),
                                           **{key: data[key] for key in ("student_number",) + FIELDS})
                    summary["created"].append(label)
                    continue
                if student.archived_at:
                    summary["conflicts"].append(f"{label} - this student was removed from the roster; restore manually if intended")
                    continue
                fill, differ = {}, []
                for key in FIELDS:
                    wanted, stored = data[key], str(getattr(student, key) or "").strip()
                    if not wanted or wanted == stored:
                        continue
                    if not stored:
                        fill[key] = wanted
                    else:
                        differ.append(f"{key}: stored '{stored}' vs file '{wanted}'")
                if fill:
                    Student.objects.filter(pk=student.pk).update(**fill, updated_at=timezone.now())
                    summary["updated"].append(f"{label} - filled {', '.join(fill)}")
                if differ:
                    summary["conflicts"].append(f"{label} - not overwritten: " + "; ".join(differ))
                elif not fill:
                    summary["unchanged"].append(label)
            if dry_run:
                transaction.set_rollback(True)

        mode = "DRY RUN - nothing was written. " if dry_run else ""
        self.stdout.write(f"{mode}Rows read: {len(rows)}")
        for key, title in (("created", "Created"), ("updated", "Completed (empty fields filled)"),
                           ("unchanged", "Already up to date"), ("conflicts", "CONFLICTS (not changed)"),
                           ("skipped", "Skipped")):
            self.stdout.write(f"{title}: {len(summary[key])}")
            for item in summary[key] if key in ("conflicts", "skipped", "updated") else []:
                self.stdout.write(f"  - {item}")
        self.stdout.write(f"Active students in the database: {Student.objects.filter(archived_at__isnull=True).count()}")
