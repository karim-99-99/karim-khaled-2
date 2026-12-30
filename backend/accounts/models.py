from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Email is the login identifier instead of username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("role", User.Role.STUDENT)
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("role", User.Role.ADMIN)
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra)

    def get_by_natural_key(self, username):
        # Login must ignore email case and surrounding spaces.
        username = (username or "").strip()
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": username})


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "طالب"
        TEACHER = "teacher", "مدرس"
        ADMIN = "admin", "مدير"

    class Gender(models.TextChoices):
        MALE = "male", "ذكر"
        FEMALE = "female", "أنثى"

    # Drop username; use email.
    username = None
    email = models.EmailField("البريد الإلكتروني", unique=True)
    full_name = models.CharField("الاسم الكامل", max_length=150)
    phone = models.CharField(
        "رقم التليفون", max_length=20, unique=True, null=True, blank=True
    )
    telegram_id = models.CharField(
        "معرف تيليجرام", max_length=64, unique=True, null=True, blank=True
    )
    telegram_username = models.CharField(
        "يوزر تيليجرام", max_length=150, blank=True, default=""
    )
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    is_test_student = models.BooleanField(default=False)
    class SchoolType(models.TextChoices):
        GOVERNMENT = "government", "حكومية"
        PRIVATE = "private", "أهلية"

    region = models.CharField("المنطقة", max_length=80, blank=True, default="")
    city = models.CharField("المدينة", max_length=80, blank=True, default="")
    school_name = models.CharField("اسم المدرسة", max_length=200, blank=True, default="")
    school_type = models.CharField(
        "نوع المدرسة",
        max_length=20,
        choices=SchoolType.choices,
        blank=True,
        default="",
    )
    guardian_phone = models.CharField(
        "جوال ولي الأمر", max_length=20, blank=True, default=""
    )
    parent_link_code = models.CharField(
        "كود ربط ولي الأمر",
        max_length=24,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="يُستخدم في رابط تليجرام: /start {code}",
    )
    taught_subject = models.ForeignKey(
        "catalog.Subject",
        related_name="teachers",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    # Required #8: each login bumps this; JWTs carry the epoch and old ones fail.
    auth_epoch = models.PositiveIntegerField(
        default=0,
        help_text="Bumped on each login to invalidate older JWTs (single session).",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    def __str__(self):
        return f"{self.full_name} ({self.email})"

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def profile_complete(self):
        if not self.is_student:
            return True
        name_parts = [part for part in (self.full_name or "").split() if part]
        if len(name_parts) < 3:
            return False
        # Email signup already collects these fields. Telegram signup does not.
        if not self.telegram_id:
            return True
        required = (
            len(name_parts) >= 2
            and bool((self.phone or "").strip())
            and bool((self.region or "").strip())
            and bool((self.city or "").strip())
            and bool((self.school_name or "").strip())
            and self.school_type in {self.SchoolType.GOVERNMENT, self.SchoolType.PRIVATE}
            and self.gender in {self.Gender.MALE, self.Gender.FEMALE}
        )
        if not required:
            return False
        # Telegram signup does not collect the profile or the terms agreement.
        if self.telegram_id and not self.terms_accepted_at:
            return False
        return True

    def _cached_active_subs(self):
        """Use prefetch `to_attr='_active_subs'` or prefetched subscriptions cache."""
        cached = getattr(self, "_active_subs", None)
        if cached is not None:
            return cached
        cache = getattr(self, "_prefetched_objects_cache", None)
        if cache is not None and "subscriptions" in cache:
            today = timezone.now().date()
            active = [s for s in self.subscriptions.all() if s.end_date >= today]
            active.sort(key=lambda s: s.end_date, reverse=True)
            return active
        return None

    @property
    def has_active_subscription(self):
        if getattr(self, "is_test_student", False):
            return True
        if hasattr(self, "_has_active_sub_cached"):
            return self._has_active_sub_cached
        cached = self._cached_active_subs()
        if cached is not None:
            self._has_active_sub_cached = bool(cached)
            return self._has_active_sub_cached
        self._has_active_sub_cached = self.subscriptions.filter(
            end_date__gte=timezone.now().date()
        ).exists()
        return self._has_active_sub_cached

    @property
    def active_subscription(self):
        if hasattr(self, "_active_subscription_cached"):
            return self._active_subscription_cached
        cached = self._cached_active_subs()
        if cached is not None:
            self._active_subscription_cached = cached[0] if cached else None
            return self._active_subscription_cached
        self._active_subscription_cached = (
            self.subscriptions.filter(end_date__gte=timezone.now().date())
            .order_by("-end_date")
            .first()
        )
        return self._active_subscription_cached


class PasswordResetChallenge(models.Model):
    """One-time reset code for a student who is signed out."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_resets")
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "expires_at"])]


class TelegramOAuthState(models.Model):
    """PKCE state for Telegram OIDC popup login (hadafak-style)."""

    state = models.CharField(max_length=64, unique=True, db_index=True)
    code_verifier = models.CharField(max_length=128)
    redirect_uri = models.URLField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    # Idempotent complete: StrictMode / double callback can hit twice.
    consumed_user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="telegram_oauth_states",
    )
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_expired(self):
        if self.consumed_at:
            return False
        return timezone.now() >= self.expires_at


class ParentTelegramLink(models.Model):
    """Parent Telegram chat linked to a student (Task 33 / B9)."""

    student = models.ForeignKey(
        User, related_name="parent_telegram_links", on_delete=models.CASCADE
    )
    chat_id = models.CharField(max_length=64, db_index=True)
    telegram_username = models.CharField(max_length=150, blank=True, default="")
    display_name = models.CharField(max_length=150, blank=True, default="")
    linked_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("student", "chat_id")
        ordering = ["-linked_at"]

    def __str__(self):
        return f"parent chat {self.chat_id} → student {self.student_id}"


class ParentReport(models.Model):
    """Stored parent Telegram message (class report or reminder)."""

    class ReportType(models.TextChoices):
        CLASS = "class", "تقرير حصة"
        REMINDER = "reminder", "تذكير مهام"

    class Status(models.TextChoices):
        SENT = "sent", "أُرسل"
        FAILED = "failed", "فشل"
        NO_PARENT = "no_parent", "لا ولي أمر"
        QUEUED = "queued", "بالانتظار"

    student = models.ForeignKey(
        User, related_name="parent_reports", on_delete=models.CASCADE
    )
    subject = models.ForeignKey(
        "catalog.Subject",
        related_name="parent_reports",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    session = models.ForeignKey(
        "scheduling.Session",
        related_name="parent_reports",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    report_type = models.CharField(
        max_length=20, choices=ReportType.choices, default=ReportType.CLASS
    )
    payload = models.JSONField(default=dict, blank=True)
    content_text = models.TextField(blank=True, default="")
    recipients = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.QUEUED
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User,
        related_name="parent_reports_created",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.report_type} student={self.student_id} ({self.status})"


class AccountingReadKey(models.Model):
    """Hashed read-only key for the accounting system. The raw key is shown once."""

    prefix = models.CharField(max_length=12)
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="accounting_keys",
    )

    class Meta:
        ordering = ["-id"]

