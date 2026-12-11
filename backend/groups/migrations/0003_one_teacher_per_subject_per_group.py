from django.db import migrations, models


def dedupe_group_subject_teachers(apps, schema_editor):
    """Keep the oldest link when a group has multiple teachers for one subject."""
    GroupTeacher = apps.get_model("groups", "GroupTeacher")
    seen = set()
    for row in GroupTeacher.objects.order_by("id").iterator():
        key = (row.group_id, row.subject_id)
        if key in seen:
            row.delete()
        else:
            seen.add(key)


class Migration(migrations.Migration):

    dependencies = [
        ("groups", "0002_teacher_subject_role"),
    ]

    operations = [
        migrations.RunPython(dedupe_group_subject_teachers, migrations.RunPython.noop),
        migrations.AlterUniqueTogether(
            name="groupteacher",
            unique_together=set(),
        ),
        migrations.AddConstraint(
            model_name="groupteacher",
            constraint=models.UniqueConstraint(
                fields=("group", "subject"),
                name="uniq_group_one_teacher_per_subject",
            ),
        ),
        migrations.AddConstraint(
            model_name="groupteacher",
            constraint=models.UniqueConstraint(
                fields=("group", "teacher", "subject"),
                name="uniq_group_teacher_subject",
            ),
        ),
    ]
