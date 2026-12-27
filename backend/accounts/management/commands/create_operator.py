from getpass import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.permissions import ADMIN, ANALYST

class Command(BaseCommand):
    help = "Create a local Sentinel operator with an interactive password."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=[ADMIN, ANALYST], required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"].strip()
        if not username or User.objects.filter(username=username).exists():
            raise CommandError("Username must be nonempty and not already exist.")
        user = User(username=username)
        password = getpass("Password (at least 12 characters): ")
        if password != getpass("Confirm password: "):
            raise CommandError("Passwords do not match.")
        try:
            user.full_clean(exclude=["password"])
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc
        user.set_password(password)
        user.save()
        group, _ = Group.objects.get_or_create(name=options["role"])
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(f"Created {username} as {options['role']}."))
