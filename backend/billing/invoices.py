"""
Gold cohort installments: local rows + Stripe invoices when keys exist.

Without STRIPE_SECRET_KEY the rows still schedule; pay URLs stay empty until keys
are added and `issue_due_installments` / `open_installment_invoice` runs.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from billing.models import InstallmentInvoice, Payment, StudentBillingProfile, Subscription
from billing.stripe_catalog import (
    LOOKUP_GOLD_INSTALLMENT,
    create_invoice_item_with_price,
    get_stripe_client,
    gold_installment_amount,
    sar_to_minor_units,
    stripe_configured,
)


def installment_rows_payload(profile: StudentBillingProfile) -> list[dict]:
    rows = list(profile.installments.all().order_by("number"))
    today = timezone.localdate()
    out = []
    for row in rows:
        overdue = (
            row.status != InstallmentInvoice.Status.PAID
            and row.due_date < today
            and row.status != InstallmentInvoice.Status.VOID
        )
        out.append(
            {
                "id": row.id,
                "number": row.number,
                "amount": str(row.amount),
                "currency": row.currency,
                "due_date": row.due_date.isoformat(),
                "status": row.status,
                "hosted_invoice_url": row.hosted_invoice_url or "",
                "stripe_invoice_id": row.stripe_invoice_id or "",
                "paid_at": row.paid_at.isoformat() if row.paid_at else None,
                "overdue": overdue,
                "payable": row.status
                in (InstallmentInvoice.Status.SCHEDULED, InstallmentInvoice.Status.OPEN)
                and bool(row.hosted_invoice_url or stripe_configured()),
            }
        )
    return out


@transaction.atomic
def ensure_cohort_installment_rows(profile: StudentBillingProfile) -> list[InstallmentInvoice]:
    """Create/update the 3 local installment rows when due dates are set."""
    if not (
        profile.installment_1_due and profile.installment_2_due and profile.installment_3_due
    ):
        return list(profile.installments.all())

    amount = gold_installment_amount()
    currency = (getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR") or "SAR").upper()
    dues = {
        1: profile.installment_1_due,
        2: profile.installment_2_due,
        3: profile.installment_3_due,
    }
    created = []
    for number, due in dues.items():
        if not due:
            continue
        row, _ = InstallmentInvoice.objects.get_or_create(
            profile=profile,
            number=number,
            defaults={
                "amount": amount,
                "currency": currency,
                "due_date": due,
                "status": InstallmentInvoice.Status.SCHEDULED,
            },
        )
        # Keep due/amount in sync if admin re-activated trial.
        changed = False
        if row.status != InstallmentInvoice.Status.PAID:
            if row.due_date != due:
                row.due_date = due
                changed = True
            if row.amount != amount:
                row.amount = amount
                changed = True
            if changed:
                row.save(update_fields=["due_date", "amount", "updated_at"])
        created.append(row)
    return created


def _ensure_stripe_customer(profile: StudentBillingProfile) -> str | None:
    if not stripe_configured():
        return None
    if profile.stripe_customer_id:
        return profile.stripe_customer_id
    stripe = get_stripe_client()
    student = profile.student
    customer = stripe.Customer.create(
        email=student.email or None,
        name=student.full_name or student.email or f"student-{student.id}",
        metadata={"maram_student_id": str(student.id)},
        preferred_locales=["ar"],
    )
    profile.stripe_customer_id = customer.id
    profile.save(update_fields=["stripe_customer_id", "updated_at"])
    return customer.id


def _price_id_for_installment() -> str:
    return (getattr(settings, "STRIPE_PRICE_GOLD_INSTALLMENT", "") or "").strip()


def open_installment_invoice(row: InstallmentInvoice, *, force: bool = False) -> InstallmentInvoice:
    """
    Finalize a Stripe invoice (send_invoice / hosted URL) for one installment.
    No-op (keeps scheduled) when Stripe is not configured.
    """
    if row.status == InstallmentInvoice.Status.PAID:
        return row
    if row.status == InstallmentInvoice.Status.VOID:
        return row

    today = timezone.localdate()
    if not force and row.due_date > today and row.number > 1:
        # Keep future installments scheduled until due (or admin force).
        return row

    if not stripe_configured():
        return row

    profile = row.profile
    customer_id = _ensure_stripe_customer(profile)
    if not customer_id:
        return row

    stripe = get_stripe_client()
    currency = (row.currency or "SAR").lower()
    price_id = _price_id_for_installment()

    if row.stripe_invoice_id:
        inv = stripe.Invoice.retrieve(row.stripe_invoice_id)
        row.hosted_invoice_url = inv.get("hosted_invoice_url") or row.hosted_invoice_url
        if inv.get("status") == "paid":
            return mark_installment_paid(row, stripe_invoice=inv)
        if inv.get("status") in ("open", "draft"):
            if inv.get("status") == "draft":
                inv = stripe.Invoice.finalize_invoice(inv.id)
            row.status = InstallmentInvoice.Status.OPEN
            row.hosted_invoice_url = inv.get("hosted_invoice_url") or ""
            row.save(
                update_fields=["status", "hosted_invoice_url", "updated_at"]
            )
            return row

    # Fresh invoice
    if price_id:
        create_invoice_item_with_price(
            stripe,
            customer_id=customer_id,
            price_id=price_id,
            metadata={
                "maram_student_id": str(profile.student_id),
                "maram_installment": str(row.number),
                "maram_installment_id": str(row.id),
            },
        )
    else:
        stripe.InvoiceItem.create(
            customer=customer_id,
            currency=currency,
            amount=sar_to_minor_units(row.amount),
            description=f"قسط الباقة الذهبية #{row.number} — مرام التحصيلي",
            metadata={
                "maram_student_id": str(profile.student_id),
                "maram_installment": str(row.number),
                "maram_installment_id": str(row.id),
                "maram_lookup": LOOKUP_GOLD_INSTALLMENT,
            },
        )

    inv = stripe.Invoice.create(
        customer=customer_id,
        collection_method="send_invoice",
        days_until_due=max((row.due_date - today).days, 0) or 1,
        metadata={
            "maram_student_id": str(profile.student_id),
            "maram_installment": str(row.number),
            "maram_installment_id": str(row.id),
        },
        pending_invoice_items_behavior="include",
    )
    if inv.get("status") == "draft":
        inv = stripe.Invoice.finalize_invoice(inv.id)
    try:
        stripe.Invoice.send_invoice(inv.id)
        inv = stripe.Invoice.retrieve(inv.id)
    except Exception:
        # finalize alone still yields a hosted URL in most cases
        pass

    row.stripe_invoice_id = inv.id
    row.hosted_invoice_url = inv.get("hosted_invoice_url") or ""
    row.status = InstallmentInvoice.Status.OPEN
    row.save(
        update_fields=[
            "stripe_invoice_id",
            "hosted_invoice_url",
            "status",
            "updated_at",
        ]
    )
    return row


def issue_due_installments(*, force_all_open: bool = False) -> dict:
    """Open Stripe invoices for installments that are due (or all scheduled if forced)."""
    today = timezone.localdate()
    qs = InstallmentInvoice.objects.filter(
        status=InstallmentInvoice.Status.SCHEDULED,
    ).select_related("profile", "profile__student")
    if not force_all_open:
        qs = qs.filter(due_date__lte=today)

    opened = 0
    skipped = 0
    errors = []
    for row in qs:
        try:
            before = row.status
            open_installment_invoice(row, force=force_all_open or row.number == 1)
            row.refresh_from_db()
            if row.status == InstallmentInvoice.Status.OPEN:
                opened += 1
            else:
                skipped += 1
            if before == row.status == InstallmentInvoice.Status.SCHEDULED:
                skipped += 1
        except Exception as exc:
            errors.append({"id": row.id, "error": str(exc)})
    refresh_overdue_freezes()
    return {
        "opened": opened,
        "skipped": skipped,
        "errors": errors,
        "stripe_configured": stripe_configured(),
    }


@transaction.atomic
def mark_installment_paid(
    row: InstallmentInvoice, *, stripe_invoice=None, reference: str = ""
) -> InstallmentInvoice:
    if row.status == InstallmentInvoice.Status.PAID:
        return row

    now = timezone.now()
    profile = StudentBillingProfile.objects.select_for_update().get(pk=row.profile_id)
    earlier = (
        profile.installments.exclude(status=InstallmentInvoice.Status.VOID)
        .exclude(status=InstallmentInvoice.Status.PAID)
        .filter(number__lt=row.number)
        .order_by("number")
        .first()
    )
    if earlier is not None:
        row = earlier
    ref = (reference or row.stripe_invoice_id or f"INSTALLMENT-{row.id}")[:120]
    existing = Payment.objects.filter(
        gateway_reference=ref, status=Payment.Status.SUCCESS, voided_at__isnull=True
    ).first()
    if existing:
        return row
    amount = row.amount
    is_test = False
    if stripe_invoice is not None:
        live = stripe_invoice.get("livemode")
        is_test = not (live is True or str(live).lower() in ("true", "1"))

    sub = (
        profile.student.subscriptions.filter(end_date__gte=timezone.localdate())
        .order_by("-end_date")
        .first()
    )
    payment = Payment.objects.create(
        subscription=sub,
        student_id=profile.student_id,
        plan=Subscription.Plan.GOLD,
        method=Payment.Method.STRIPE,
        amount=amount,
        status=Payment.Status.SUCCESS,
        gateway_reference=ref,
        pay_kind="installment",
        is_test=is_test,
        paid_at=now,
    )

    row.status = InstallmentInvoice.Status.PAID
    row.paid_at = now
    row.payment = payment
    if stripe_invoice:
        row.stripe_invoice_id = stripe_invoice.get("id") or row.stripe_invoice_id
        row.hosted_invoice_url = (
            stripe_invoice.get("hosted_invoice_url") or row.hosted_invoice_url
        )
    row.save()

    if row.number == 1:
        profile.installment_1_paid_at = now
        from billing.plan_engine import lock_student_plan, season_end_for

        lock_student_plan(profile.student)
        season_end = season_end_for(profile.student)
        today = timezone.localdate()
        if sub:
            sub.end_date = season_end
            sub.plan = Subscription.Plan.GOLD
            sub.save(update_fields=["end_date", "plan"])
        else:
            Subscription.objects.create(
                student_id=profile.student_id,
                plan=Subscription.Plan.GOLD,
                start_date=today,
                end_date=season_end,
            )
    elif row.number == 2:
        profile.installment_2_paid_at = now
    elif row.number == 3:
        profile.installment_3_paid_at = now

    # Clear freeze when the overdue installment is paid.
    profile.content_unlock_frozen = False
    profile.content_unlock_frozen_at = None
    profile.save()
    refresh_overdue_freezes(profile_id=profile.id)
    return row


def refresh_overdue_freezes(*, profile_id: int | None = None) -> int:
    """
    Freeze new lesson unlocks when installment 2 or 3 is overdue and unpaid.
    Installment 1 overdue does not freeze (student still on/after trial pay wall).
    """
    from billing.clock import billing_today

    today = billing_today()
    qs = StudentBillingProfile.objects.all()
    if profile_id:
        qs = qs.filter(id=profile_id)

    frozen = 0
    for profile in qs:
        from billing.clock import billing_today

        today = billing_today()
        overdue_later = profile.installments.filter(
            number__gte=2,
            due_date__lt=today,
        ).exclude(status=InstallmentInvoice.Status.PAID).exclude(
            status=InstallmentInvoice.Status.VOID
        )
        should_freeze = overdue_later.exists()
        if should_freeze and not profile.content_unlock_frozen:
            profile.content_unlock_frozen = True
            profile.content_unlock_frozen_at = timezone.now()
            profile.save(
                update_fields=[
                    "content_unlock_frozen",
                    "content_unlock_frozen_at",
                    "updated_at",
                ]
            )
            frozen += 1
        elif not should_freeze and profile.content_unlock_frozen:
            profile.content_unlock_frozen = False
            profile.content_unlock_frozen_at = None
            profile.save(
                update_fields=[
                    "content_unlock_frozen",
                    "content_unlock_frozen_at",
                    "updated_at",
                ]
            )
    return frozen


def handle_stripe_invoice_paid(invoice: dict) -> InstallmentInvoice | None:
    meta = invoice.get("metadata") or {}
    installment_id = meta.get("maram_installment_id")
    stripe_id = invoice.get("id") or ""
    row = None
    if installment_id and str(installment_id).isdigit():
        row = InstallmentInvoice.objects.filter(id=int(installment_id)).first()
    if row is None and stripe_id:
        row = InstallmentInvoice.objects.filter(stripe_invoice_id=stripe_id).first()
    if row is None:
        return None
    return mark_installment_paid(row, stripe_invoice=invoice, reference=stripe_id)
