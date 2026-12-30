from django.db import migrations


def link_sessions(apps, schema_editor):
    Session = apps.get_model("scheduling", "Session")
    Lesson = apps.get_model("catalog", "Lesson")
    for session in Session.objects.filter(lesson_id__isnull=True).exclude(title=""):
        lesson = (
            Lesson.objects.filter(subject_id=session.subject_id, title=session.title)
            .order_by("id")
            .first()
        )
        if lesson:
            session.lesson_id = lesson.id
            session.save(update_fields=["lesson_id"])


class Migration(migrations.Migration):
    dependencies = [
        ("scheduling", "0012_weekly_availability"),
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(link_sessions, migrations.RunPython.noop),
    ]
