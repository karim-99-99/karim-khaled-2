from django.db import migrations, models


def create_test_student(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    if User.objects.filter(is_test_student=True).exists():
        return
    user = User(
        email="trial-student@platform.test",
        full_name="طالب تجريبي للمنصة",
        role="student",
        is_active=True,
        is_test_student=True,
        school_name="تجربة",
        region="الرياض",
        city="الرياض",
        school_type="government",
        gender="male",
        password="!",
    )
    user.save()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0011_profile_email_reset"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="is_test_student",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(create_test_student, migrations.RunPython.noop),
    ]
