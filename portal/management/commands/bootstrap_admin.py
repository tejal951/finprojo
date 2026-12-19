import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from portal.models import AdminBootstrap, StaffUser


class Command(BaseCommand):
    help = "Create or set the initial super-admin once using deployment secrets."

    def handle(self, *args, **options):
        email = os.environ.get("INITIAL_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("INITIAL_ADMIN_PASSWORD", "")
        if not email and not password:
            self.stdout.write("Initial admin bootstrap skipped; no admin secrets configured.")
            return
        if not email or not password:
            raise CommandError("Set both INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD.")
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("INITIAL_ADMIN_EMAIL must be a valid email address.") from error

        User = get_user_model()
        try:
            validate_password(password, user=User(email=email))
        except ValidationError as error:
            raise CommandError("INITIAL_ADMIN_PASSWORD is too weak: {}".format(" ".join(error.messages))) from error
        with transaction.atomic():
            _, created = AdminBootstrap.objects.get_or_create(email=email)
            if not created:
                self.stdout.write("Initial admin bootstrap already completed; no changes made.")
                return

            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                User.objects.create_superuser(
                    email=email,
                    password=password,
                    name="FinProp Administrator",
                )
            else:
                user.set_password(password)
                user.role = StaffUser.Role.SUPER_ADMIN
                user.is_staff = True
                user.is_superuser = True
                user.is_active = True
                user.save()

        self.stdout.write("Initial super-admin configured for {}.".format(email))
