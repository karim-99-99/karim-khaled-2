"""Free-trial request / activation and public billing payload for students."""

from __future__ import annotations

from datetime import date as date_cls
from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.models import AdminAuditLog
from .models import Payment, StudentBillingProfile, Subscription

ALLOWED_TRIAL_DAYS = (7, 10)
RIYADH = ZoneInfo("Asia/Riyadh")
TRIAL_TELEGRAM_TEXT = "الرجاء تفعيل الاشتراك المجاني"


def _parse_iso_date(value: str | None, fallback: str) -> date_cls:
    raw = (value or fallback or "").strip()
    parsed = parse_date(raw)
    if parsed:
        return parsed
    return parse_date(fallback) or timezone.localdate()


def _as_date(value) -> date_cls | None:
    if value is None or value == "":
        return None
    if isinstance(value, date_cls) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    return parse_date(str(value).strip()[:10])


def _riyadh_day_start_utc(day: date_cls) -> datetime:
    return datetime.combine(day, time.min, tzinfo=RIYADH).astimezone(dt_timezone.utc)


def _riyadh_day_end_exclusive_utc(day: date_cls) -> datetime:
    """Trial stays active through the end calendar day in Asia/Riyadh."""
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=RIYADH).astimezone(
        dt_timezone.utc
    )


def billing_payload(user) -> dict | None:
    """Safe public/admin summary of a student's billing profile."""
    if user is None or not getattr(user, "is_student", False):
        return None
    profile = getattr(user, "billing_profile", None)
    if profile is None:
        try:
            profile = StudentBillingProfile.objects.filter(student_id=user.id).first()
        except Exception:
            profile = None
    if profile is None:
        from billing.manual_offers import offers_payload

        return {
            "exists": False,
            "billing_mode": None,
            "has_admin_notes": False,
            "exception_kind": "",
            "trial_days": None,
            "trial_requested": False,
            "trial_requested_at": None,
            "can_request_trial": True,
            "trial_started_at": None,
            "trial_ends_at": None,
            "trial_active": False,
            "trial_ended": False,
            "first_lesson_only": True,
            "needs_first_payment": False,
            "installment_1_due": None,
            "installment_2_due": None,
            "installment_3_due": None,
            "installment_1_paid": False,
            "installment_2_paid": False,
            "installment_3_paid": False,
            "content_unlock_frozen": False,
            "installments": [],
            "offers": offers_payload(user),
            "pay_url": "",
            "next_installment": None,
            "telegram_text": TRIAL_TELEGRAM_TEXT,
        }

    now = timezone.now()
    trial_active = bool(
        profile.trial_ends_at
        and profile.trial_started_at
        and profile.trial_started_at <= now < profile.trial_ends_at
    )
    trial_ended = bool(profile.trial_ends_at and now >= profile.trial_ends_at)
    trial_requested = bool(profile.trial_requested_at) and not profile.trial_started_at
    can_request_trial = (not profile.trial_started_at) and (not bool(profile.trial_requested_at))
    from billing.invoices import installment_rows_payload
    from billing.manual_offers import offers_payload

    paid1 = bool(profile.installment_1_paid_at)
    # Remind during the last 2 days of trial and after it ends, until first pay.
    remind = False
    if profile.trial_ends_at and not paid1:
        remind = now >= (profile.trial_ends_at - timedelta(days=2))

    installments = installment_rows_payload(profile)
    open_pay = next(
        (
            r
            for r in installments
            if r["status"] in ("open", "scheduled") and r["number"] == 1 and not paid1
        ),
        None,
    )
    next_due = next(
        (r for r in installments if r["status"] in ("open", "scheduled") and r.get("overdue")),
        None,
    ) or next(
        (r for r in installments if r["status"] in ("open", "scheduled")),
        None,
    )

    return {
        "exists": True,
        "billing_mode": profile.billing_mode,
        "billing_mode_label": profile.get_billing_mode_display(),
        "has_admin_notes": profile.has_admin_notes,
        "exception_kind": profile.exception_kind or "",
        "exception_kind_label": (
            profile.get_exception_kind_display() if profile.exception_kind else ""
        ),
        "admin_notes": profile.admin_notes or "",
        "trial_days": profile.trial_days,
        "trial_requested": trial_requested,
        "trial_requested_at": profile.trial_requested_at.isoformat()
        if profile.trial_requested_at
        else None,
        "can_request_trial": can_request_trial,
        "trial_started_at": profile.trial_started_at.isoformat()
        if profile.trial_started_at
        else None,
        "trial_ends_at": profile.trial_ends_at.isoformat() if profile.trial_ends_at else None,
        "trial_active": trial_active,
        "trial_ended": trial_ended,
        # During free week (before installment 1): first lesson videos/materials only.
        "first_lesson_only": bool(trial_active and not paid1),
        "needs_first_payment": remind and not paid1,
        "installment_1_due": profile.installment_1_due.isoformat()
        if profile.installment_1_due
        else None,
        "installment_2_due": profile.installment_2_due.isoformat()
        if profile.installment_2_due
        else None,
        "installment_3_due": profile.installment_3_due.isoformat()
        if profile.installment_3_due
        else None,
        "installment_1_paid": paid1,
        "installment_2_paid": bool(profile.installment_2_paid_at),
        "installment_3_paid": bool(profile.installment_3_paid_at),
        "content_unlock_frozen": bool(profile.content_unlock_frozen),
        "content_unlock_frozen_at": profile.content_unlock_frozen_at.isoformat()
        if profile.content_unlock_frozen_at
        else None,
        "installments": installments,
        "offers": offers_payload(user),
        "pay_url": (open_pay or next_due or {}).get("hosted_invoice_url") or "",
        "next_installment": next_due,
        "telegram_text": TRIAL_TELEGRAM_TEXT,
    }


@transaction.atomic
def request_free_trial(*, student, actor=None) -> StudentBillingProfile:
    """Student opts into the free-week path (pending admin CS activation)."""
    if not getattr(student, "is_student", False):
        raise ValueError("الطلب متاح للطلبة فقط")

    profile, _ = StudentBillingProfile.objects.select_for_update().get_or_create(
        student=student
    )
    if profile.trial_started_at:
        raise ValueError("تم تفعيل التجربة المجانية مسبقاً")

    if not profile.trial_requested_at:
        profile.trial_requested_at = timezone.now()
        profile.save(update_fields=["trial_requested_at", "updated_at"])
        AdminAuditLog.objects.create(
            actor=actor or student,
            action="request_free_trial",
            detail={"student": student.id},
        )
    return profile


@transaction.atomic
def activate_free_trial(
    *,
    student,
    actor,
    days: int | None = None,
    has_admin_notes: bool,
    exception_kind: str = "",
    admin_notes: str = "",
    start_date=None,
    end_date=None,
) -> tuple[StudentBillingProfile, Subscription]:
    start_day = _as_date(start_date)
    end_day = _as_date(end_date)

    if start_day and end_day:
        if end_day < start_day:
            raise ValueError("تاريخ نهاية التجربة قبل تاريخ البداية")
        days = (end_day - start_day).days + 1
        if days < 1:
            raise ValueError("مدة التجربة غير صحيحة")
    else:
        if days is None:
            days = 7
        try:
            days = int(days)
        except (TypeError, ValueError) as exc:
            raise ValueError("مدة التجربة يجب أن تكون 7 أو 10 أيام") from exc
        if days not in ALLOWED_TRIAL_DAYS:
            raise ValueError("مدة التجربة يجب أن تكون 7 أو 10 أيام")
        start_day = timezone.localdate()
        end_day = start_day + timedelta(days=days - 1)

    has_notes = bool(has_admin_notes)
    kind = (exception_kind or "").strip()
    if has_notes:
        mode = StudentBillingProfile.BillingMode.MANUAL
        valid_kinds = {
            c[0]
            for c in StudentBillingProfile.ExceptionKind.choices
            if c[0]
        }
        if kind not in valid_kinds:
            raise ValueError("اختر نوع الملاحظة / الاستثناء")
    else:
        mode = StudentBillingProfile.BillingMode.COHORT_AUTO
        kind = ""

    now = timezone.now()
    trial_start = _riyadh_day_start_utc(start_day)
    trial_end = _riyadh_day_end_exclusive_utc(end_day)
    today = timezone.localdate()

    profile, _ = StudentBillingProfile.objects.select_for_update().get_or_create(
        student=student
    )
    profile.billing_mode = mode
    profile.has_admin_notes = has_notes
    profile.exception_kind = kind
    profile.admin_notes = (admin_notes or "").strip()
    profile.trial_days = days
    if not profile.trial_requested_at:
        profile.trial_requested_at = now
    profile.trial_started_at = trial_start
    profile.trial_ends_at = trial_end
    profile.content_unlock_frozen = False
    profile.content_unlock_frozen_at = None

    if mode == StudentBillingProfile.BillingMode.COHORT_AUTO:
        profile.installment_1_due = end_day
        profile.installment_2_due = _parse_iso_date(
            getattr(settings, "GOLD_INSTALLMENT_2_DUE", None), "2027-03-01"
        )
        profile.installment_3_due = _parse_iso_date(
            getattr(settings, "GOLD_INSTALLMENT_3_DUE", None), "2027-04-01"
        )
    else:
        # Manual path: dues left empty for admin/Stripe Dashboard later.
        profile.installment_1_due = None
        profile.installment_2_due = None
        profile.installment_3_due = None

    profile.save()

    if mode == StudentBillingProfile.BillingMode.COHORT_AUTO:
        from billing.invoices import ensure_cohort_installment_rows, open_installment_invoice

        rows = ensure_cohort_installment_rows(profile)
        # Try to prepare invoice #1 early (works when Stripe keys exist).
        first = next((r for r in rows if r.number == 1), None)
        if first is not None:
            try:
                open_installment_invoice(first, force=True)
            except Exception:
                pass

    current = (
        student.subscriptions.filter(end_date__gte=today).order_by("-end_date").first()
    )
    start = current.end_date if current else today
    # Cover through admin-chosen end day (and any existing sub).
    end = max(start + timedelta(days=days), end_day, trial_end.date())
    sub = Subscription.objects.create(
        student=student,
        plan=Subscription.Plan.GOLD,
        start_date=min(today, start_day),
        end_date=end,
    )
    Payment.objects.create(
        subscription=sub,
        student=student,
        plan=Subscription.Plan.GOLD,
        method=Payment.Method.TRIAL,
        amount=0,
        status=Payment.Status.SUCCESS,
        gateway_reference="ADMIN-TRIAL",
        paid_at=now,
    )
    if not student.is_active:
        student.is_active = True
        student.save(update_fields=["is_active"])

    AdminAuditLog.objects.create(
        actor=actor,
        action="activate_free_trial",
        detail={
            "student": student.id,
            "days": days,
            "start_date": start_day.isoformat(),
            "end_date": end_day.isoformat(),
            "billing_mode": mode,
            "has_admin_notes": has_notes,
            "exception_kind": kind,
            "trial_started_at": trial_start.isoformat(),
            "trial_ends_at": trial_end.isoformat(),
            "subscription_id": sub.id,
        },
    )
    return profile, sub
