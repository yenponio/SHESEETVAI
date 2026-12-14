"""Create an OSA administrator login, or set a new password for an existing one.

    venv\\Scripts\\python.exe manage.py create_osa_account --email osa@example.com
    venv\\Scripts\\python.exe manage.py create_osa_account --email guard@example.com --role guard

The password is typed at a hidden prompt (twice) and stored only as a hash.
"""
import getpass

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from students.models import OSAAccount
from students.osa_auth import hash_password


class Command(BaseCommand):
    help = "Create an OSA account or reset its password (password stored as a hash)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--role", choices=["osa", "guard"], default="osa",
                            help="osa = full OSA workspace (default); guard = gate review page only.")

    def handle(self, *args, email, role, **options):
        email = email.strip()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Enter a valid email address.") from error
        password = getpass.getpass("Password: ")
        if len(password) < 8:
            raise CommandError("Use at least 8 characters.")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("The passwords do not match. Nothing was changed.")
        account = OSAAccount.objects.filter(email__iexact=email).first()
        role = role.upper()
        if account:
            account.password = hash_password(password)
            account.role = role
            account.save(update_fields=["password", "role"])
            self.stdout.write(f"Password updated for {account.email} ({account.get_role_display()}).")
        else:
            account = OSAAccount.objects.create(email=email, password=hash_password(password), role=role)
            self.stdout.write(f"Account created: {email} ({account.get_role_display()}).")
