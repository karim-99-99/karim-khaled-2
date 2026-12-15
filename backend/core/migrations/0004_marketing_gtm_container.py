from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_marketing_config"),
    ]

    operations = [
        migrations.AddField(
            model_name="marketingconfig",
            name="gtm_container_id",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Google Tag Manager container id, e.g. GTM-XXXXXXX",
                max_length=32,
            ),
        ),
    ]
