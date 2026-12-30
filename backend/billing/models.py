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
        DIAMOND = "diamond", "الخطة الماسية"

    # Tiers that include live classes with the teacher.
    LIVE_PLANS = ("gold", "quarterly", "yearly", "diamond")

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="subscriptions",
        on_delete=models.CASCADE,
    )
    plan = models.CharField(max_length=10, choices=Plan.choices)
    start_date = models.DateField(default=timezone.now)
    end_date = models.DateField()
    subjects = models.JSONField(default=list, blank=True)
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
    original_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    pay_kind = models.CharField(max_length=20, blank=True, default="")
    is_test = models.BooleanField(default=False)
    needs_review = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="recorded_payments",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    note = models.CharField(max_length=240, blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["gateway_reference"],
                condition=models.Q(voided_at__isnull=True)
                & ~models.Q(gateway_reference="")
                & ~models.Q(method="trial")
                & ~models.Q(gateway_reference="ADMIN-GRANT"),
                name="unique_active_payment_reference",
            )
        ]

    def __str__(self):
        return f"{self.student.full_name} - {self.get_method_display()} - {self.status}"


class PaymentPlanVersion(models.Model):
    """Immutable snapshot of the public payment plan. A save creates a new row."""

    version = models.PositiveIntegerField(unique=True)
    installment_count = models.PositiveSmallIntegerField(default=3)
    later_due_dates = models.JSONField(default=list)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=5)
    season_end = models.DateField()
    gold_price = models.DecimalField(max_digits=10, decimal_places=2, default=990)
    biology_price = models.DecimalField(max_digits=10, decimal_places=2, default=1190)
    four_subject_price = models.DecimalField(max_digits=10, decimal_places=2, default=3960)
    note = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="payment_plan_versions",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]

    def __str__(self):
        return f"Plan v{self.version}"


class StudentPlanLock(models.Model):
    """Plan frozen for a student at the first payment."""

    class Status(models.TextChoices):
        ACTIVE = "active", "نشطة"
        CANCELLED = "cancelled", "ملغاة"

    class Kind(models.TextChoices):
        GOLD = "gold", "ذهبية"
        DIAMOND = "diamond", "ماسية"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="plan_locks",
        on_delete=models.CASCADE,
    )
    version = models.ForeignKey(PaymentPlanVersion, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.GOLD)
    subjects = models.JSONField(default=list)
    list_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=5)
    season_end = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    locked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-locked_at"]


class DiamondOffer(models.Model):
    """Custom subject plan sent by an admin. Gold stays active until the first payment."""

    class Status(models.TextChoices):
        SENT = "sent", "مرسلة"
        PAID = "paid", "مدفوعة"
        CANCELLED = "cancelled", "ملغاة"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="diamond_offers",
        on_delete=models.CASCADE,
    )
    subjects = models.JSONField(default=list)
    list_price = models.DecimalField(max_digits=10, decimal_places=2)
    installment_amounts = models.JSONField(default=list)
    full_price = models.DecimalField(max_digits=10, decimal_places=2)
    plan_version = models.ForeignKey(PaymentPlanVersion, on_delete=models.PROTECT)
    credit_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SENT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="sent_diamond_offers",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class CheckoutAttempt(models.Model):
    """A Stripe Checkout Session. Access changes only after the webhook confirms it."""

    class Status(models.TextChoices):
        PENDING = "pending", "قيد الانتظار"
        PAID = "paid", "مدفوعة"
        CANCELLED = "cancelled", "ملغاة"
        REVIEW = "review", "محتاجة مراجعة"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="checkout_attempts",
        on_delete=models.CASCADE,
    )
    session_id = models.CharField(max_length=120, unique=True)
    pay_kind = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    original_amount = models.DecimalField(max_digits=10, decimal_places=2)
    plan_version = models.PositiveIntegerField(default=1)
    installment_numbers = models.JSONField(default=list)
    diamond_offer = models.ForeignKey(
        DiamondOffer, null=True, blank=True, on_delete=models.SET_NULL
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
