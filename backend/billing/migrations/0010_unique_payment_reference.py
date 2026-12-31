from django.db import migrations, models


def dedupe_payment_references(apps, schema_editor):
    Payment = apps.get_model("billing", "Payment")
    seen = set()
    rows = (
        Payment.objects.exclude(gateway_reference="")
        .exclude(method="trial")
        .exclude(gateway_reference="ADMIN-GRANT")
        .filter(voided_at__isnull=True)
        .order_by("id")
    )
    for row in rows:
        key = row.gateway_reference
        if key in seen:
            row.gateway_reference = f"{key[:100]}-dup-{row.id}"
            row.needs_review = True
            row.save(update_fields=["gateway_reference", "needs_review"])
        else:
            seen.add(key)


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0009_payment_plans_and_access"),
    ]

    operations = [
        migrations.RunPython(dedupe_payment_references, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="payment",
            constraint=models.UniqueConstraint(
                condition=(
                    models.Q(("voided_at__isnull", True))
                    & ~models.Q(("gateway_reference", ""))
                    & ~models.Q(("method", "trial"))
                    & ~models.Q(("gateway_reference", "ADMIN-GRANT"))
                ),
                fields=("gateway_reference",),
                name="unique_active_payment_reference",
            ),
        ),
    ]
