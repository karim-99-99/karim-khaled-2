from django.db import migrations

MARAM_GTM_ID = "GTM-PW3P48M8"


def set_maram_gtm_container(apps, schema_editor):
    MarketingConfig = apps.get_model("core", "MarketingConfig")
    cfg, _ = MarketingConfig.objects.get_or_create(pk=1, defaults={"seats_left": 7})
    if not (cfg.gtm_container_id or "").strip():
        cfg.gtm_container_id = MARAM_GTM_ID
        cfg.save(update_fields=["gtm_container_id"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_marketing_gtm_container"),
    ]

    operations = [
        migrations.RunPython(set_maram_gtm_container, noop_reverse),
    ]
