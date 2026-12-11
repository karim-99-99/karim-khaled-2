from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0004_student_billing_profile_and_trial_payment"),
    ]

    operations = [
        migrations.AddField(
            model_name="studentbillingprofile",
            name="content_unlock_frozen_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="payment",
            name="method",
            field=models.CharField(
                choices=[
                    ("card", "بطاقة بنكية"),
                    ("vodafone_cash", "فودافون كاش"),
                    ("wallet", "محفظة إلكترونية"),
                    ("manual", "تفعيل إداري"),
                    ("trial", "تجربة مجانية"),
                    ("stripe", "Stripe"),
                ],
                max_length=15,
            ),
        ),
        migrations.CreateModel(
            name="InstallmentInvoice",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("number", models.PositiveSmallIntegerField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=10)),
                ("currency", models.CharField(default="SAR", max_length=3)),
                ("due_date", models.DateField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("scheduled", "مجدولة"),
                            ("open", "بانتظار الدفع"),
                            ("paid", "مدفوعة"),
                            ("void", "ملغاة"),
                        ],
                        default="scheduled",
                        max_length=12,
                    ),
                ),
                (
                    "stripe_invoice_id",
                    models.CharField(blank=True, default="", max_length=64),
                ),
                ("hosted_invoice_url", models.URLField(blank=True, default="")),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "payment",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="installment_invoices",
                        to="billing.payment",
                    ),
                ),
                (
                    "profile",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="installments",
                        to="billing.studentbillingprofile",
                    ),
                ),
            ],
            options={
                "ordering": ["number", "id"],
            },
        ),
        migrations.AddConstraint(
            model_name="installmentinvoice",
            constraint=models.UniqueConstraint(
                fields=("profile", "number"),
                name="uniq_billing_profile_installment_number",
            ),
        ),
    ]
