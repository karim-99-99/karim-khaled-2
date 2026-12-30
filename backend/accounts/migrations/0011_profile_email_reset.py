from django.db import migrations, models
import django.db.models.deletion
import django.db.models.functions


def lowercase_emails(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    seen = {}
    duplicates = []
    for user in User.objects.all().only("id", "email"):
        normalized = (user.email or "").strip().lower()
        if normalized in seen and seen[normalized] != user.id:
            duplicates.append(normalized)
        else:
            seen[normalized] = user.id
    if duplicates:
        raise RuntimeError(
            "Duplicate emails that differ only by case must be reviewed before this migration."
        )
    for user in User.objects.all().only("id", "email"):
        normalized = (user.email or "").strip().lower()
        if user.email != normalized:
            user.email = normalized
            user.save(update_fields=["email"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0010_user_auth_epoch"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="terms_accepted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="PasswordResetChallenge",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code_hash", models.CharField(max_length=64)),
                ("expires_at", models.DateTimeField()),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="password_resets",
                        to="accounts.user",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="passwordresetchallenge",
            index=models.Index(fields=["user", "expires_at"], name="accounts_pa_user_id_7d0f0a_idx"),
        ),
        migrations.RunPython(lowercase_emails, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                django.db.models.functions.Lower("email"),
                name="accounts_user_email_lower_uniq",
            ),
        ),
    ]
