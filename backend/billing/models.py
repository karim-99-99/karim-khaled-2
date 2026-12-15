from django.conf import settings
from django.db import models
from django.utils import timezone


class Subscription(models.Model):
    class Plan(models.TextChoices):
        SILVER = "silver", "الباقة الفضية"
        GOLD = "gold", "الباقة الذهبية"
        # Legacy duration-based plans kept so existing rows still display.
        MONTHLY = "monthly", "شهري"
        QUARTERLY = "quarterly", "فصلي"
        YEARLY = "yearly", "سنوي"

    # Tiers that include live classes with the teacher.
    LIVE_PLANS = ("gold", "quarterly", "yearly")

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="subscriptions",
        on_delete=models.CASCADE,
    )
    plan = models.CharField(max_length=10, choices=Plan.choices)
    start_date = models.DateField(default=timezone.now)
    end_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-end_date"]

    def __str__(self):
        return f"{self.student.full_name} - {self.get_plan_display()}"

    @property
    def is_active(self):
        return self.end_date >= timezone.now().date()

    @property
    def days_remaining(self):
        return max((self.end_date - timezone.now().date()).days, 0)


class StudentBillingProfile(models.Model):
    """
    Per-student billing path for Gold semi-automatic invoices + free trial.
    Created/updated when admin activates the free trial.
    """

    class BillingMode(models.TextChoices):
        COHORT_AUTO = "cohort_auto", "شبه أوتوماتيك (لا ملاحظات)"
        MANUAL = "manual", "مانوال (توجد ملاحظات)"

    class ExceptionKind(models.TextChoices):
        NONE = "", "—"
        CUSTOM_DATES = "custom_dates", "أقساط بتواريخ مختلفة"
        FULL_CASH = "full_cash", "سداد كامل ٩٩٠"
        ONE_CLASS = "one_class", "حصة واحدة"
        ONE_SUBJECT = "one_subject", "مادة واحدة"
        TWO_SUBJECTS = "two_subjects", "مادتين"
        PRIVATE = "private", "درس خصوصي"
        OTHER = "other", "أخرى"

    student = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        related_name="billing_profile",
        on_delete=models.CASCADE,
    )
    billing_mode = models.CharField(
        max_length=20,
        choices=BillingMode.choices,
        default=BillingMode.COHORT_AUTO,
    )
    has_admin_notes = models.BooleanField(default=False)
    exception_kind = models.CharField(
        max_length=20, choices=ExceptionKind.choices, blank=True, default=""
    )
    admin_notes = models.TextField(blank=True, default="")
    trial_days = models.PositiveSmallIntegerField(default=7)
    # Student pressed «تفعيل الأسبوع المجاني» (self-activate or legacy request).
    trial_requested_at = models.DateTimeField(null=True, blank=True)
    trial_started_at = models.DateTimeField(null=True, blank=True)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    installment_1_due = models.DateField(null=True, blank=True)
    installment_2_due = models.DateField(null=True, blank=True)
    installment_3_due = models.DateField(null=True, blank=True)
    installment_1_paid_at = models.DateTimeField(null=True, blank=True)
    installment_2_paid_at = models.DateTimeField(null=True, blank=True)
    installment_3_paid_at = models.DateTimeField(null=True, blank=True)
    # When true, schedule unlocks stop opening new lessons (late installment).
    content_unlock_frozen = models.BooleanField(default=False)
    content_unlock_frozen_at = models.DateTimeField(null=True, blank=True)
    stripe_customer_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"BillingProfile student={self.student_id} mode={self.billing_mode}"


class InstallmentInvoice(models.Model):
    """One of the three gold cohort invoices (semi-automatic path)."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "مجدولة"
        OPEN = "open", "بانتظار الدفع"
        PAID = "paid", "مدفوعة"
        VOID = "void", "ملغاة"

    profile = models.ForeignKey(
        StudentBillingProfile,
        related_name="installments",
        on_delete=models.CASCADE,
    )
    number = models.PositiveSmallIntegerField()  # 1, 2, or 3
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="SAR")
    due_date = models.DateField()
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.SCHEDULED
    )
    stripe_invoice_id = models.CharField(max_length=64, blank=True, default="")
    hosted_invoice_url = models.URLField(blank=True, default="")
    payment = models.ForeignKey(
        "Payment",
        related_name="installment_invoices",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "number"],
                name="uniq_billing_profile_installment_number",
            )
        ]

    def __str__(self):
        return f"Installment #{self.number} profile={self.profile_id} {self.status}"


class ManualBillingOffer(models.Model):
    """
    One-off / exception billing (paths B, D–G): full cash, one class, one/two
    subjects, private lesson, or other custom amount.
    """

    class Kind(models.TextChoices):
        FULL_CASH = "full_cash", "سداد كامل ٩٩٠"
        ONE_CLASS = "one_class", "حصة واحدة"
        ONE_SUBJECT = "one_subject", "مادة واحدة"
        TWO_SUBJECTS = "two_subjects", "مادتين"
        PRIVATE = "private", "درس خصوصي"
        OTHER = "other", "أخرى"

    class Status(models.TextChoices):
        DRAFT = "draft", "مسودة"
        OPEN = "open", "بانتظار الدفع"
        PAID = "paid", "مدفوعة"
        VOID = "void", "ملغاة"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="billing_offers",
        on_delete=models.CASCADE,
    )
    profile = models.ForeignKey(
        StudentBillingProfile,
        related_name="offers",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="SAR")
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.DRAFT
    )
    stripe_invoice_id = models.CharField(max_length=64, blank=True, default="")
    hosted_invoice_url = models.URLField(blank=True, default="")
    payment = models.ForeignKey(
        "Payment",
        related_name="billing_offers",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Offer {self.kind} student={self.student_id} {self.amount} {self.status}"


class Payment(models.Model):
    class Method(models.TextChoices):
        # Student self-serve: bank/card only. Legacy wallet/vodafone kept for old rows.
        CARD = "card", "حساب بنكي / بطاقة"
        VODAFONE_CASH = "vodafone_cash", "فودافون كاش (متوقف)"
        WALLET = "wallet", "محفظة إلكترونية (متوقف)"
        MANUAL = "manual", "تفعيل إداري"
        TRIAL = "trial", "تجربة مجانية"
        STRIPE = "stripe", "Stripe"

    class Status(models.TextChoices):
        PENDING = "pending", "قيد الانتظار"
        SUCCESS = "success", "ناجحة"
        FAILED = "failed", "فاشلة"

    subscription = models.ForeignKey(
        Subscription,
        related_name="payments",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="payments", on_delete=models.CASCADE
    )
    plan = models.CharField(max_length=10, choices=Subscription.Plan.choices)
    method = models.CharField(max_length=15, choices=Method.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    gateway_reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.student.full_name} - {self.get_method_display()} - {self.status}"
