"""Create an OSA administrator login, or set a new password for an existing one.

    venv\\Scripts\\python.exe manage.py create_osa_account --email osa@example.com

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

    def handle(self, *args, email, **options):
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
        if account:
            account.password = hash_password(password)
            account.save(update_fields=["password"])
            self.stdout.write(f"Password updated for {account.email}.")
        else:
            OSAAccount.objects.create(email=email, password=hash_password(password))
            self.stdout.write(f"OSA account created: {email}.")
