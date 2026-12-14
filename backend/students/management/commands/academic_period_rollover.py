"""Run the automatic semester transition now.

The transition also runs by itself before any record is saved and before any
current-semester page loads, so scheduling this command (for example with
Windows Task Scheduler, daily after midnight) is optional. Safe to run often:
it changes nothing unless the active semester's end date has passed.

    venv\\Scripts\\python.exe manage.py academic_period_rollover
"""
from django.core.management.base import BaseCommand

from students.academic_periods import rollover


class Command(BaseCommand):
    help = "Archive an academic period whose end date has passed and start the scheduled next one."

    def handle(self, *args, **options):
        changes = rollover()
        if not changes:
            self.stdout.write("No semester transition was due.")
        for action, label in changes:
            self.stdout.write(f"{action.title()}: {label}")
