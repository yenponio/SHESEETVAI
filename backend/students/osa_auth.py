"""OSA account passwords: hashed with Django's password hashers.

Accounts created before hashing was introduced may still hold a plain-text
password. Such a password is still accepted once, and is replaced by its hash
on that successful check (migration 0017 also hashes every stored password).
Passwords are never logged or returned.
"""
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.utils.crypto import constant_time_compare

from .models import OSAAccount


def is_hashed(value):
    try:
        identify_hasher(value or "")
        return True
    except ValueError:
        return False


def hash_password(raw):
    return make_password(raw)


def verify_osa_account(email, password):
    """Return the OSAAccount for a correct email and password, else None."""
    email = str(email or "").strip()
    password = str(password or "")
    if not email or not password:
        return None
    account = OSAAccount.objects.filter(email__iexact=email).first()
    if not account:
        hash_password(password)  # similar timing whether or not the email exists
        return None
    if is_hashed(account.password):
        return account if check_password(password, account.password) else None
    if constant_time_compare(account.password, password):
        account.password = hash_password(password)
        account.save(update_fields=["password"])
        return account
    return None
