from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0009_parent_telegram_reports"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="auth_epoch",
            field=models.PositiveIntegerField(
                default=0,
                help_text="Bumped on each login to invalidate older JWTs (single session).",
            ),
        ),
    ]
