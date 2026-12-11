from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("billing", "0003_silver_gold_plans"),
    ]

    operations = [
        migrations.CreateModel(
            name="StudentBillingProfile",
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
                (
                    "billing_mode",
                    models.CharField(
                        choices=[
                            ("cohort_auto", "شبه أوتوماتيك (لا ملاحظات)"),
                            ("manual", "مانوال (توجد ملاحظات)"),
                        ],
                        default="cohort_auto",
                        max_length=20,
                    ),
                ),
                ("has_admin_notes", models.BooleanField(default=False)),
                (
                    "exception_kind",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("", "—"),
                            ("custom_dates", "أقساط بتواريخ مختلفة"),
                            ("full_cash", "سداد كامل ٩٩٠"),
                            ("one_class", "حصة واحدة"),
                            ("one_subject", "مادة واحدة"),
                            ("two_subjects", "مادتين"),
                            ("private", "درس خصوصي"),
                            ("other", "أخرى"),
                        ],
                        default="",
                        max_length=20,
                    ),
                ),
                ("admin_notes", models.TextField(blank=True, default="")),
                ("trial_days", models.PositiveSmallIntegerField(default=7)),
                ("trial_started_at", models.DateTimeField(blank=True, null=True)),
                ("trial_ends_at", models.DateTimeField(blank=True, null=True)),
                ("installment_1_due", models.DateField(blank=True, null=True)),
                ("installment_2_due", models.DateField(blank=True, null=True)),
                ("installment_3_due", models.DateField(blank=True, null=True)),
                ("installment_1_paid_at", models.DateTimeField(blank=True, null=True)),
                ("installment_2_paid_at", models.DateTimeField(blank=True, null=True)),
                ("installment_3_paid_at", models.DateTimeField(blank=True, null=True)),
                ("content_unlock_frozen", models.BooleanField(default=False)),
                (
                    "stripe_customer_id",
                    models.CharField(blank=True, default="", max_length=64),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "student",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="billing_profile",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-updated_at"],
            },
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
                ],
                max_length=15,
            ),
        ),
    ]
