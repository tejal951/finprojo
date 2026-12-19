from django.db import migrations, models


DEPARTMENT_ROLES = {"finance", "real_estate", "architecture", "interior"}


def backfill_staff_departments(apps, schema_editor):
    StaffUser = apps.get_model("portal", "StaffUser")
    for user in StaffUser.objects.filter(role__in=DEPARTMENT_ROLES).iterator():
        if not user.departments:
            user.departments = [user.role]
            user.save(update_fields=["departments"])


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0007_architecturecontent_architectureasset_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffuser",
            name="departments",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AlterField(
            model_name="staffuser",
            name="role",
            field=models.CharField(
                choices=[
                    ("super_admin", "Super Admin"),
                    ("finance", "Finance"),
                    ("real_estate", "Real Estate"),
                    ("architecture", "Architecture"),
                    ("interior", "Interior"),
                    ("support", "Support"),
                    ("unassigned", "No department access"),
                ],
                default="support",
                max_length=20,
            ),
        ),
        migrations.RunPython(backfill_staff_departments, migrations.RunPython.noop),
    ]
