from django.db import migrations


def start_trials(apps, schema_editor):
    from billing.trial import start_signup_trials_for_existing_students

    start_signup_trials_for_existing_students()


def noop(apps, schema_editor):
    return


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0007_trial_requested_at"),
        ("accounts", "0010_user_auth_epoch"),
    ]

    operations = [
        migrations.RunPython(start_trials, noop),
    ]
