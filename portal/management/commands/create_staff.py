from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email


class Command(BaseCommand):
    help = "Create a department or support staff account."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument(
            "--role",
            required=True,
            choices=("finance", "real_estate", "architecture", "interior", "support"),
        )
        parser.add_argument("--name", default="")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError("Enter a valid staff email address.")
        user_model = get_user_model()
        if user_model.objects.filter(email__iexact=email).exists():
            raise CommandError("A staff account already exists for that email.")

        password = getpass("Password: ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            raise CommandError("The passwords did not match.")
        try:
            validate_password(password)
        except Exception as error:
            raise CommandError(str(error)) from error

        user_model.objects.create_user(
            email=email,
            password=password,
            name=options["name"].strip(),
            role=options["role"],
        )
        self.stdout.write(self.style.SUCCESS(f"Created {options['role']} staff account: {email}"))
