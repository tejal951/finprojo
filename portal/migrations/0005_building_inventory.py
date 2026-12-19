from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0004_adminbootstrap"),
    ]

    operations = [
        migrations.CreateModel(
            name="BuildingInventory",
            fields=[
                ("id", models.CharField(max_length=32, primary_key=True, serialize=False)),
                ("property_id", models.TextField(db_index=True)),
                ("building_name", models.CharField(max_length=150)),
                ("flat_types", models.JSONField(default=dict)),
                ("total_flats", models.PositiveIntegerField(default=0)),
                ("available_flats", models.PositiveIntegerField(default=0)),
                ("booked_flats", models.PositiveIntegerField(default=0)),
                ("under_discussion_flats", models.PositiveIntegerField(default=0)),
                ("last_updated", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["building_name", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("property_id", "building_name"),
                        name="unique_building_name_per_property",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BuildingInventoryHistory",
            fields=[
                ("id", models.CharField(max_length=32, primary_key=True, serialize=False)),
                ("building_id", models.CharField(db_index=True, max_length=32)),
                ("property_id", models.TextField(db_index=True)),
                ("action", models.CharField(max_length=10)),
                ("snapshot", models.JSONField()),
                ("changed_by", models.EmailField(blank=True, default="", max_length=254)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
    ]
