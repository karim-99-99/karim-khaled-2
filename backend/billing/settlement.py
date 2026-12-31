"""Apply a confirmed payment. Stripe webhook and admin recording share this path."""

from __future__ import annotations

from decimal import Decimal

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from billing.clock import billing_today
from billing.models import (
    CheckoutAttempt,
    DiamondOffer,
    InstallmentInvoice,
    Payment,
    StudentBillingProfile,
    StudentPlanLock,
    Subscription,
)
from billing.plan_engine import (
    ALL_SUBJECTS,
    active_lock,
    any_installment_paid,
    current_plan,
    lock_student_plan,
    money,
    quote_for,
    season_end_for,
    sync_unlocked_installments,
)


def _profile(student) -> StudentBillingProfile:
    profile, _ = StudentBillingProfile.objects.get_or_create(student=student)
    return profile


def _ensure_rows(profile):
    if not profile.installments.exclude(status=InstallmentInvoice.Status.VOID).exists():
        if not profile.installment_1_due:
            profile.installment_1_due = billing_today()
            profile.save(update_fields=["installment_1_due", "updated_at"])
        sync_unlocked_installments(profile)
    elif not any_installment_paid(profile):
        sync_unlocked_installments(profile)


def _one_subscription(student, *, plan, subjects, season_end):
    today = billing_today()
    current = (
        student.subscriptions.filter(end_date__gte=today).order_by("-end_date", "-id").first()
    )
    extras = student.subscriptions.filter(end_date__gte=today)
    if current:
        extras.exclude(pk=current.pk).update(end_date=today - timedelta(days=1))
        current.plan = plan
        current.end_date = season_end
        current.subjects = list(subjects)
        current.save(update_fields=["plan", "end_date", "subjects"])
        return current
    return Subscription.objects.create(
        student=student,
        plan=plan,
        start_date=today,
        end_date=season_end,
        subjects=list(subjects),
    )


def _mark_paid_flags(profile):
    paid_numbers = set(
        profile.installments.filter(status=InstallmentInvoice.Status.PAID).values_list(
            "number", flat=True
        )
    )
    now = timezone.now()
    fields = []
    if 1 in paid_numbers and not profile.installment_1_paid_at:
        profile.installment_1_paid_at = now
        fields.append("installment_1_paid_at")
    if 2 in paid_numbers and not profile.installment_2_paid_at:
        profile.installment_2_paid_at = now
        fields.append("installment_2_paid_at")
    if 3 in paid_numbers and not profile.installment_3_paid_at:
        profile.installment_3_paid_at = now
        fields.append("installment_3_paid_at")
    if fields:
        fields.append("updated_at")
        profile.save(update_fields=fields)


def _void_open_invoices(rows):
    for row in rows:
        if row.status == InstallmentInvoice.Status.PAID:
            continue
        row.status = InstallmentInvoice.Status.VOID
        row.hosted_invoice_url = ""
        row.save(update_fields=["status", "hosted_invoice_url", "updated_at"])


@transaction.atomic
def settle_confirmed_payment(
    student,
    *,
    pay_kind: str,
    amount,
    original_amount=None,
    installment_numbers=None,
    reference: str = "",
    method: str = Payment.Method.STRIPE,
    actor=None,
    is_test: bool = False,
    diamond_offer: DiamondOffer | None = None,
    note: str = "",
) -> Payment:
    reference = (reference or "").strip()
    if reference:
        existing = Payment.objects.filter(
            gateway_reference=reference, status=Payment.Status.SUCCESS, voided_at__isnull=True
        ).first()
        if existing:
            return existing

    amount = money(amount)
    original = money(original_amount if original_amount is not None else amount)
    discount = money(original - amount) if original >= amount else money(0)
    profile = _profile(student)
    _ensure_rows(profile)
    profile = StudentBillingProfile.objects.select_for_update().get(pk=profile.pk)

    if diamond_offer and diamond_offer.status == DiamondOffer.Status.CANCELLED:
        return Payment.objects.create(
            student=student,
            plan=Subscription.Plan.DIAMOND,
            method=method,
            amount=amount,
            original_amount=original,
            discount_amount=discount,
            pay_kind=pay_kind,
            status=Payment.Status.SUCCESS,
            gateway_reference=reference[:120],
            is_test=is_test,
            needs_review=True,
            recorded_by=actor,
            note=note or "دفعة على خطة ملغية",
            paid_at=timezone.now(),
        )

    lock = active_lock(student)
    kind = "gold"
    subjects = list(ALL_SUBJECTS)
    plan_code = Subscription.Plan.GOLD

    if diamond_offer and diamond_offer.status == DiamondOffer.Status.SENT:
        kind = "diamond"
        subjects = list(diamond_offer.subjects or [])
        plan_code = Subscription.Plan.DIAMOND
        # First diamond payment replaces the gold schedule.
        if lock and lock.kind == StudentPlanLock.Kind.GOLD:
            lock.status = StudentPlanLock.Status.CANCELLED
            lock.save(update_fields=["status"])
        _void_open_invoices(
            profile.installments.exclude(status=InstallmentInvoice.Status.PAID)
        )
        amounts = [money(a) for a in (diamond_offer.installment_amounts or [])]
        version = diamond_offer.plan_version
        later = list(version.later_due_dates or [])
        first_due = profile.installment_1_due or billing_today()
        for index, part in enumerate(amounts, start=1):
            due = first_due if index == 1 else date_or(later, index - 2, first_due)
            InstallmentInvoice.objects.update_or_create(
                profile=profile,
                number=index,
                defaults={
                    "amount": part,
                    "due_date": due,
                    "status": InstallmentInvoice.Status.SCHEDULED,
                    "hosted_invoice_url": "",
                },
            )
        # Drop gold paid-flags; credit is already inside the diamond amounts.
        profile.installment_1_paid_at = None
        profile.installment_2_paid_at = None
        profile.installment_3_paid_at = None
        profile.save(
            update_fields=[
                "installment_1_paid_at",
                "installment_2_paid_at",
                "installment_3_paid_at",
                "updated_at",
            ]
        )
        lock_student_plan(
            student,
            kind="diamond",
            subjects=subjects,
            list_price=diamond_offer.list_price,
            version=version,
        )
        diamond_offer.status = DiamondOffer.Status.PAID
        diamond_offer.paid_at = timezone.now()
        diamond_offer.save(update_fields=["status", "paid_at"])
    elif lock:
        kind = lock.kind
        subjects = list(lock.subjects or ALL_SUBJECTS)
        plan_code = (
            Subscription.Plan.DIAMOND if kind == "diamond" else Subscription.Plan.GOLD
        )
    else:
        lock_student_plan(student, kind="gold", subjects=subjects, list_price=current_plan().gold_price)

    numbers = list(installment_numbers or [])
    rows = list(profile.installments.order_by("number"))
    if pay_kind == "full":
        numbers = [row.number for row in rows if row.status != InstallmentInvoice.Status.VOID]
    elif pay_kind == "remaining":
        numbers = [
            row.number
            for row in rows
            if row.status not in (InstallmentInvoice.Status.PAID, InstallmentInvoice.Status.VOID)
        ]
    unpaid_numbers = [
        row.number
        for row in rows
        if row.status not in (InstallmentInvoice.Status.PAID, InstallmentInvoice.Status.VOID)
    ]
    if pay_kind == "installment":
        # A payment always settles the oldest unpaid installment first.
        take = len(numbers) or 1
        numbers = unpaid_numbers[:take]
    elif not numbers:
        quote = quote_for(student)
        numbers = quote["options"]["installment"]["numbers"] or [1]

    now = timezone.now()
    season_end = season_end_for(student)
    sub = _one_subscription(student, plan=plan_code, subjects=subjects, season_end=season_end)
    payment = Payment.objects.create(
        subscription=sub,
        student=student,
        plan=plan_code,
        method=method,
        amount=amount,
        original_amount=original,
        discount_amount=discount,
        pay_kind=pay_kind,
        status=Payment.Status.SUCCESS,
        gateway_reference=reference[:120],
        is_test=is_test,
        recorded_by=actor,
        note=note,
        paid_at=now,
    )
    for row in rows:
        if row.number in numbers and row.status != InstallmentInvoice.Status.VOID:
            row.status = InstallmentInvoice.Status.PAID
            row.paid_at = now
            row.payment = payment
            row.hosted_invoice_url = ""
            row.save()
    _mark_paid_flags(profile)
    profile.content_unlock_frozen = False
    profile.content_unlock_frozen_at = None
    profile.save(update_fields=["content_unlock_frozen", "content_unlock_frozen_at", "updated_at"])
    from billing.invoices import refresh_overdue_freezes

    refresh_overdue_freezes(profile_id=profile.id)
    return payment


def date_or(values, index, fallback):
    from datetime import date

    if index < 0 or index >= len(values):
        return fallback
    raw = values[index]
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw)[:10])


@transaction.atomic
def undo_payment(payment: Payment, *, actor=None) -> Payment:
    if payment.voided_at:
        return payment
    payment.voided_at = timezone.now()
    payment.note = ((payment.note or "") + " · تم التراجع").strip(" ·")
    payment.save(update_fields=["voided_at", "note"])
    profile = _profile(payment.student)
    for row in profile.installments.filter(payment=payment):
        row.status = InstallmentInvoice.Status.SCHEDULED
        row.paid_at = None
        row.payment = None
        row.save(update_fields=["status", "paid_at", "payment", "updated_at"])
    paid_numbers = set(
        profile.installments.filter(status=InstallmentInvoice.Status.PAID).values_list(
            "number", flat=True
        )
    )
    profile.installment_1_paid_at = profile.installment_1_paid_at if 1 in paid_numbers else None
    profile.installment_2_paid_at = profile.installment_2_paid_at if 2 in paid_numbers else None
    profile.installment_3_paid_at = profile.installment_3_paid_at if 3 in paid_numbers else None
    profile.save()
    if not paid_numbers:
        lock = active_lock(payment.student)
        if lock:
            lock.status = StudentPlanLock.Status.CANCELLED
            lock.save(update_fields=["status"])
    if actor:
        payment.note = f"{payment.note} · {actor.id}"
        payment.save(update_fields=["note"])
    return payment


def mark_attempt_paid(attempt: CheckoutAttempt, payment: Payment):
    attempt.status = CheckoutAttempt.Status.PAID
    attempt.paid_at = timezone.now()
    attempt.save(update_fields=["status", "paid_at"])
    return payment
