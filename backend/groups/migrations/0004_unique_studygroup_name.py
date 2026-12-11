from django.db import migrations, models


def dedupe_group_names(apps, schema_editor):
    """Rename exact duplicate names so unique=True can be applied safely."""
    StudyGroup = apps.get_model("groups", "StudyGroup")
    seen = {}
    for group in StudyGroup.objects.order_by("id"):
        key = (group.name or "").strip()
        if not key:
            key = f"مجموعة-{group.id}"
            group.name = key
            group.save(update_fields=["name"])
            seen[key.casefold()] = 1
            continue
        fold = key.casefold()
        if fold not in seen:
            seen[fold] = 1
            if group.name != key:
                group.name = key
                group.save(update_fields=["name"])
            continue
        seen[fold] += 1
        n = seen[fold]
        new_name = f"{key} ({n})"
        while StudyGroup.objects.filter(name=new_name).exclude(pk=group.pk).exists():
            n += 1
            new_name = f"{key} ({n})"
        seen[fold] = n
        group.name = new_name
        group.save(update_fields=["name"])


class Migration(migrations.Migration):
    dependencies = [
        ("groups", "0003_one_teacher_per_subject_per_group"),
    ]

    operations = [
        migrations.RunPython(dedupe_group_names, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="studygroup",
            name="name",
            field=models.CharField(max_length=120, unique=True),
        ),
    ]
