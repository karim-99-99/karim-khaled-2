from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0006_manual_billing_offer"),
    ]

    operations = [
        migrations.AddField(
            model_name="studentbillingprofile",
            name="trial_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
