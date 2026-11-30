from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def attach_existing_slots_to_this_week(apps, schema_editor):
    TeacherAvailability = apps.get_model("scheduling", "TeacherAvailability")
    today = datetime.now(ZoneInfo("Asia/Riyadh")).date()
    saturday = today - timedelta(days=(today.weekday() - 5) % 7)
    TeacherAvailability.objects.filter(week_start__isnull=True).update(week_start=saturday)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("scheduling", "0011_class_ratings"),
    ]

    operations = [
        migrations.AddField(
            model_name="teacheravailability",
            name="week_start",
            field=models.DateField(blank=True, db_index=True, null=True),
        ),
        migrations.RunPython(attach_existing_slots_to_this_week, migrations.RunPython.noop),
        migrations.CreateModel(
            name="AdminClosedWindow",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("week_start", models.DateField(db_index=True)),
                ("weekday", models.PositiveSmallIntegerField()),
                ("start_time", models.TimeField()),
                ("end_time", models.TimeField()),
                (
                    "teacher",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="closed_windows",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["week_start", "weekday", "start_time", "id"],
            },
        ),
    ]
