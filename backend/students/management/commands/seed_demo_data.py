"""Fill a DEMO database with made-up students and activity, to try out the charts.

Refuses to run on the real database. Use it only with a separate file:

    set SHESEETVAI_DB_FILE=demo.sqlite3
    venv\\Scripts\\python.exe manage.py migrate
    venv\\Scripts\\python.exe manage.py seed_demo_data

Everything created is fictional: names are invented, emails use example.test,
and barcodes start with 99. It adds an active academic period, about two months
of ID scans, AI inspections, OSA decisions, official violations, emails and a
few lost-ID reports, and a demo OSA login (osa@test.local / test1234).
Running it again adds nothing once demo data exists (use --reset to rebuild).

    manage.py seed_demo_data --roster --entries 100 --days 30   (real student list, 100 entries)
    manage.py seed_demo_data --add-students 25 --days 30           (add invented students, keep the rest)
"""
import random
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from students.models import (AcademicPeriod, AccessAttempt, AIInspection, EntryLog, GateCycle, LostIDReport,
                             OSAAccount, Student, Violation, ViolationEmail, ViolationReport)
from students.osa_auth import hash_password

SCHOOLS = [
    "School of Engineering and Architecture", "School of Computing", "School of Hospitality and Tourism Management",
    "School of Business and Accountancy", "School of Education", "College of Criminal Justice Education and Forensics",
    "School of Arts and Sciences", "School of Nursing and Allied Medical Sciences",
]
FIRST = ["Andrea", "Bea", "Carlo", "Diego", "Elisa", "Francis", "Gabriel", "Hannah", "Isabel", "Joaquin", "Kristine",
         "Luis", "Maria", "Nico", "Olivia", "Paolo", "Queenie", "Rafael", "Sofia", "Tristan", "Ulysses", "Vince",
         "Wynona", "Xavier", "Ysabel", "Zach", "Angelo", "Bianca", "Cedric", "Danica"]
LAST = ["Aquino", "Bautista", "Castillo", "Dizon", "Estrada", "Flores", "Garcia", "Herrera", "Ignacio", "Jimenez",
        "Lim", "Mendoza", "Navarro", "Ocampo", "Pascual", "Quiambao", "Ramos", "Santos", "Torres", "Uy", "Villanueva",
        "Yap", "Zamora", "David", "Manalo", "Lacson", "Tolentino", "Salazar", "Rivera", "Cruz"]
TYPES = ["Shoulders exposed", "Knees exposed", "Midriff exposed", "Slippers detected"]
TYPE_WEIGHTS = [5, 6, 2, 3]
DEMO_PREFIX = "99"


def at(day, rng):
    moment = datetime.combine(day, time(rng.randint(7, 17), rng.randint(0, 59), rng.randint(0, 59)))
    return timezone.make_aware(moment, timezone.get_default_timezone())


class Command(BaseCommand):
    help = "Fill a separate demo database with fictional students and activity (never the real database)."

    def add_arguments(self, parser):
        parser.add_argument("--students", type=int, default=100, help="Number of invented students (ignored with --roster).")
        parser.add_argument("--roster", action="store_true", help="Use the real student list (data/students.csv) instead of invented students.")
        parser.add_argument("--entries", type=int, default=0, help="Create exactly this many gate entries (0 = daily activity for --days).")
        parser.add_argument("--add-students", type=int, default=0,
                            help="Add this many invented students with activity, keeping existing demo data.")
        parser.add_argument("--days", type=int, default=60)
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data in this demo database first.")
        parser.add_argument("--seed", type=int, default=2026, help="Random seed, for repeatable data.")

    def handle(self, *args, students, roster, entries, days, reset, seed, add_students, **options):
        database = str(settings.DATABASES["default"]["NAME"])
        if "demo" not in database.lower():
            raise CommandError(f"Refusing to add fake data to {database}. Run it on a demo database: "
                               "set SHESEETVAI_DB_FILE=demo.sqlite3 first.")
        if add_students:
            return self._add_students(add_students, days, seed)
        if AccessAttempt.objects.exists() or Student.objects.filter(student_number__startswith="DEMO").exists():
            if not reset:
                self.stdout.write("Demo data already exists. Use --reset to rebuild it.")
                return
            self._reset()
        rng = random.Random(seed)
        today = timezone.localdate()
        with transaction.atomic():
            OSAAccount.objects.get_or_create(email="osa@test.local", defaults={"password": hash_password("test1234")})
            OSAAccount.objects.get_or_create(email="guard@test.local", defaults={"password": hash_password("test1234"), "role": "GUARD"})
            period, _ = AcademicPeriod.objects.get_or_create(
                academic_year=f"{today.year if today.month >= 6 else today.year - 1}-{(today.year if today.month >= 6 else today.year - 1) + 1}",
                semester="FIRST" if today.month >= 6 else "SECOND",
                defaults={"start_date": today - timedelta(days=days + 5), "end_date": today + timedelta(days=45)})
            if not AcademicPeriod.objects.filter(is_active=True).exists():
                AcademicPeriod.objects.filter(pk=period.pk).update(is_active=True, activated_at=timezone.now())

            people = []
            if roster:
                from django.core.management import call_command
                call_command("seed_students", stdout=self.stdout)
                people = list(Student.objects.filter(archived_at__isnull=True))
            for index in range(0 if roster else students):
                name = f"{rng.choice(LAST)}, {rng.choice(FIRST)} {chr(65 + index % 26)}."
                people.append(Student.objects.create(
                    student_number=f"DEMO{index + 1:04d}", barcode=f"{DEMO_PREFIX}{index + 1:011d}", full_name=name,
                    email=f"demo{index + 1:03d}@example.test", college=SCHOOLS[index % len(SCHOOLS)],
                    year_level=str(rng.randint(1, 4)), student_status="Enrolled", date_registered=today - timedelta(days=days)))
            # Some students are repeat offenders, so the ranking and thresholds show up.
            risk = {student.pk: rng.choice([0.05, 0.1, 0.15, 0.25, 0.35]) for student in people}

            counts = {"scans": 0, "violations": 0, "entered": 0}
            school_days = [today - timedelta(days=offset) for offset in range(days, -1, -1)
                           if (today - timedelta(days=offset)).weekday() != 6]  # no classes on Sundays
            if entries:
                while counts["entered"] < entries:
                    student = rng.choice(people)
                    self._scan(student, rng.choice(school_days), risk[student.pk], rng, counts)
            else:
                for day in school_days:
                    for student in rng.sample(people, k=rng.randint(len(people) // 3, len(people) // 2)):
                        self._scan(student, day, risk[student.pk], rng, counts)
            if not roster:
                for student in rng.sample(people, k=3):
                    LostIDReport.objects.create(student=student, notes="Demo lost ID")
        self.stdout.write(f"Demo data ready: {len(people)} students, {counts['scans']} ID scans, "
                          f"{counts['entered']} entries, {counts['violations']} official violations over {days} days.")
        self.stdout.write("Login: osa@test.local / test1234")

    def _add_students(self, number, days, seed):
        """Add invented students and their activity without touching existing data."""
        rng = random.Random(seed + Student.objects.count())
        today = timezone.localdate()
        start = Student.objects.filter(student_number__startswith="DEMO").count()
        counts = {"scans": 0, "violations": 0, "entered": 0}
        with transaction.atomic():
            OSAAccount.objects.get_or_create(email="osa@test.local", defaults={"password": hash_password("test1234")})
            if not AcademicPeriod.objects.filter(is_active=True).exists():
                raise CommandError("No active academic period in this demo database. Run seed_demo_data first.")
            used = set(Student.objects.values_list("full_name", flat=True))
            people = []
            for index in range(start, start + number):
                name = f"{rng.choice(LAST)}, {rng.choice(FIRST)} {chr(65 + index % 26)}."
                while name in used:
                    name = f"{rng.choice(LAST)}, {rng.choice(FIRST)} {chr(65 + rng.randrange(26))}."
                used.add(name)
                people.append(Student.objects.create(
                    student_number=f"DEMO{index + 1:04d}", barcode=f"{DEMO_PREFIX}{index + 1:011d}", full_name=name,
                    email=f"demo{index + 1:03d}@example.test", college=SCHOOLS[index % len(SCHOOLS)],
                    year_level=str(rng.randint(1, 4)), student_status="Enrolled", date_registered=today - timedelta(days=days)))
            risk = {student.pk: rng.choice([0.03, 0.06, 0.1, 0.15, 0.3]) for student in people}
            for offset in range(days, -1, -1):
                day = today - timedelta(days=offset)
                if day.weekday() == 6:
                    continue
                for student in rng.sample(people, k=rng.randint(len(people) // 4, len(people) // 2)):
                    self._scan(student, day, risk[student.pk], rng, counts)
            for student in rng.sample(people, k=min(2, len(people))):
                LostIDReport.objects.create(student=student, notes="Demo lost ID")
        self.stdout.write(f"Added {number} demo students: {counts['scans']} ID scans, {counts['entered']} entries, "
                          f"{counts['violations']} official violations over {days} days.")
        self.stdout.write(f"Students in this demo database now: {Student.objects.filter(archived_at__isnull=True).count()}")

    def _scan(self, student, day, risk, rng, counts):
        when = at(day, rng)
        attempt = AccessAttempt.objects.create(student=student, barcode_scanned=student.barcode)
        flagged = rng.random() < risk
        types = sorted(set(rng.choices(TYPES, weights=TYPE_WEIGHTS, k=rng.choice([1, 1, 2])))) if flagged else []
        ai_result = "VIOLATION" if flagged else ("VIOLATION" if rng.random() < 0.03 else "PASS")
        if ai_result == "VIOLATION" and not types:
            types = [rng.choices(TYPES, weights=TYPE_WEIGHTS)[0]]
        if ai_result == "PASS":
            decision, outcome = "REJECTED", "ENTERED"
        elif flagged:
            decision = "CONFIRMED_DENY" if rng.random() < 0.2 else "CONFIRMED_ALLOW"
            outcome = "DENIED" if decision == "CONFIRMED_DENY" else ("WALKED_AWAY" if rng.random() < 0.05 else "ENTERED")
        else:  # AI false alarm cleared by OSA
            decision, outcome = "REJECTED", "ENTERED"
        entered = outcome == "ENTERED"
        AccessAttempt.objects.filter(pk=attempt.pk).update(
            scan_time=when, entered=entered, gate_opened=outcome != "DENIED", processed=True,
            has_violation=decision.startswith("CONFIRMED"), violation_type=", ".join(types) if decision.startswith("CONFIRMED") else "")
        GateCycle.objects.create(attempt=attempt, phase="CLOSED", outcome=outcome,
                                 message="Demo gate cycle")
        inspection = AIInspection.objects.create(student=student, attempt=attempt, ai_result=ai_result,
                                                 violations=types if ai_result == "VIOLATION" else [],
                                                 confirmation_status=decision)
        AIInspection.objects.filter(pk=inspection.pk).update(
            detected_at=when + timedelta(seconds=20), reviewed_at=when + timedelta(seconds=60), recorded=True,
            remarks="Automatic: AI passed the student." if ai_result == "PASS" else "")
        if entered:
            entry, _ = EntryLog.objects.get_or_create(attempt=attempt)
            EntryLog.objects.filter(pk=entry.pk).update(entry_time=when + timedelta(seconds=90))
        counts["scans"] += 1
        counts["entered"] += int(entered)
        # Official violation: confirmed + entered, at most one per student per day.
        if decision == "CONFIRMED_ALLOW" and entered and not ViolationReport.objects.filter(
                student=student, confirmed_entry=True, report_time__date=day).exists():
            report = ViolationReport.objects.create(student=student, inspection=inspection,
                                                    violation_type=", ".join(types), confirmed_entry=True)
            ViolationReport.objects.filter(pk=report.pk).update(report_time=when + timedelta(seconds=95))
            for item in types:
                violation = Violation.objects.create(student=student, inspection=inspection, violation_type=item)
                Violation.objects.filter(pk=violation.pk).update(detected_at=when + timedelta(seconds=95))
            email = ViolationEmail.objects.create(report=report, inspection=inspection,
                                                  status=rng.choices(["SENT", "FAILED", "SKIPPED"], weights=[18, 1, 1])[0])
            ViolationEmail.objects.filter(pk=email.pk).update(created_at=when + timedelta(seconds=96),
                                                              sent_at=when + timedelta(minutes=1) if email.status == "SENT" else None)
            counts["violations"] += 1

    def _reset(self):
        # Demo database only (checked in handle): clear all activity and invented students.
        ViolationEmail.objects.all().delete()
        ViolationReport.objects.all().delete()
        Violation.objects.all().delete()
        AIInspection.objects.all().delete()
        AccessAttempt.objects.all().delete()
        LostIDReport.objects.all().delete()
        Student.objects.filter(student_number__startswith="DEMO").delete()
        self.stdout.write("Removed previous demo data.")
