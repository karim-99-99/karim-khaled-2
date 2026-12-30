"""Manual / exception billing offers (full cash, one class, subjects, private)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from billing.invoices import _ensure_stripe_customer
from billing.models import (
    InstallmentInvoice,
    ManualBillingOffer,
    Payment,
    StudentBillingProfile,
    Subscription,
)
from billing.stripe_catalog import (
    LOOKUP_GOLD_FULL,
    create_invoice_item_with_price,
    get_stripe_client,
    gold_full_amount,
    gold_installment_amount,
    sar_to_minor_units,
    stripe_configured,
)
from core.models import AdminAuditLog


KIND_DEFAULT_TITLES = {
    ManualBillingOffer.Kind.FULL_CASH: "الباقة الذهبية — سداد كامل",
    ManualBillingOffer.Kind.ONE_CLASS: "حصة واحدة",
    ManualBillingOffer.Kind.ONE_SUBJECT: "مادة واحدة",
    ManualBillingOffer.Kind.TWO_SUBJECTS: "مادتين",
    ManualBillingOffer.Kind.PRIVATE: "درس خصوصي",
    ManualBillingOffer.Kind.OTHER: "عرض مخصص",
}


def _dec(value, fallback="0") -> Decimal:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(str(fallback)).quantize(Decimal("0.01"))


def offers_payload(student) -> list[dict]:
    rows = ManualBillingOffer.objects.filter(student=student).order_by("-created_at")[:20]
    out = []
    for row in rows:
        out.append(
            {
                "id": row.id,
                "kind": row.kind,
                "kind_label": row.get_kind_display(),
                "title": row.title,
                "description": row.description,
                "amount": str(row.amount),
                "currency": row.currency,
                "due_date": row.due_date.isoformat() if row.due_date else None,
                "status": row.status,
                "hosted_invoice_url": row.hosted_invoice_url or "",
                "paid_at": row.paid_at.isoformat() if row.paid_at else None,
                "payable": row.status
                in (ManualBillingOffer.Status.DRAFT, ManualBillingOffer.Status.OPEN),
            }
        )
    return out


def _get_or_create_profile(student) -> StudentBillingProfile:
    profile, _ = StudentBillingProfile.objects.get_or_create(student=student)
    return profile


@transaction.atomic
def set_custom_installment_schedule(
    *,
    student,
    actor,
    due1,
    due2,
    due3,
    amount1=None,
    amount2=None,
    amount3=None,
    admin_notes: str = "",
) -> StudentBillingProfile:
    """Path C: admin sets 3 custom due dates (and optional amounts)."""
    d1 = parse_date(str(due1)) if due1 else None
    d2 = parse_date(str(due2)) if due2 else None
    d3 = parse_date(str(due3)) if due3 else None
    if not (d1 and d2 and d3):
        raise ValueError("حدد تواريخ الأقساط الثلاثة بصيغة YYYY-MM-DD")
    from billing.clock import billing_today

    today = billing_today()
    if d1 < today or d2 < today or d3 < today:
        raise ValueError("تواريخ الأقساط ما تكونش في الماضي")
    if not (d1 < d2 < d3):
        raise ValueError("الأقساط لازم تكون بالترتيب: الأول قبل التاني، والتاني قبل التالت")

    default_amt = gold_installment_amount()
    a1 = _dec(amount1, default_amt) if amount1 not in (None, "") else default_amt
    a2 = _dec(amount2, default_amt) if amount2 not in (None, "") else default_amt
    a3 = _dec(amount3, default_amt) if amount3 not in (None, "") else default_amt

    profile = _get_or_create_profile(student)
    profile.billing_mode = StudentBillingProfile.BillingMode.MANUAL
    profile.has_admin_notes = True
    profile.exception_kind = StudentBillingProfile.ExceptionKind.CUSTOM_DATES
    if admin_notes:
        profile.admin_notes = admin_notes
    profile.installment_1_due = d1
    profile.installment_2_due = d2
    profile.installment_3_due = d3
    profile.content_unlock_frozen = False
    profile.content_unlock_frozen_at = None
    profile.save()

    currency = (getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR") or "SAR").upper()
    amounts = {1: a1, 2: a2, 3: a3}
    dues = {1: d1, 2: d2, 3: d3}
    for number in (1, 2, 3):
        row, created = InstallmentInvoice.objects.get_or_create(
            profile=profile,
            number=number,
            defaults={
                "amount": amounts[number],
                "currency": currency,
                "due_date": dues[number],
                "status": InstallmentInvoice.Status.SCHEDULED,
            },
        )
        if not created and row.status != InstallmentInvoice.Status.PAID:
            row.amount = amounts[number]
            row.due_date = dues[number]
            row.currency = currency
            row.save(update_fields=["amount", "due_date", "currency", "updated_at"])

    # Allow issue/open for manual custom schedules too.
    AdminAuditLog.objects.create(
        actor=actor,
        action="set_custom_installments",
        detail={
            "student": student.id,
            "dues": [d1.isoformat(), d2.isoformat(), d3.isoformat()],
            "amounts": [str(a1), str(a2), str(a3)],
        },
    )
    return profile


@transaction.atomic
def create_manual_offer(
    *,
    student,
    actor,
    kind: str,
    amount=None,
    title: str = "",
    description: str = "",
    due_date=None,
    open_now: bool = True,
) -> ManualBillingOffer:
    valid = {c[0] for c in ManualBillingOffer.Kind.choices}
    if kind not in valid:
        raise ValueError("نوع العرض غير معروف")

    if amount in (None, ""):
        if kind == ManualBillingOffer.Kind.FULL_CASH:
            amount = gold_full_amount()
        else:
            raise ValueError("أدخل مبلغ العرض")
    amount = _dec(amount)
    if amount <= 0:
        raise ValueError("المبلغ يجب أن يكون أكبر من صفر")

    profile = _get_or_create_profile(student)
    profile.billing_mode = StudentBillingProfile.BillingMode.MANUAL
    profile.has_admin_notes = True
    if kind in dict(StudentBillingProfile.ExceptionKind.choices):
        profile.exception_kind = kind
    profile.save(update_fields=["billing_mode", "has_admin_notes", "exception_kind", "updated_at"])

    due = parse_date(str(due_date)) if due_date else timezone.localdate()
    offer = ManualBillingOffer.objects.create(
        student=student,
        profile=profile,
        kind=kind,
        title=(title or KIND_DEFAULT_TITLES.get(kind, "عرض")).strip()[:200],
        description=(description or "").strip(),
        amount=amount,
        currency=(getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR") or "SAR").upper(),
        due_date=due,
        status=ManualBillingOffer.Status.DRAFT,
    )
    AdminAuditLog.objects.create(
        actor=actor,
        action="create_manual_offer",
        detail={
            "student": student.id,
            "offer_id": offer.id,
            "kind": kind,
            "amount": str(amount),
        },
    )
    if open_now:
        open_manual_offer_invoice(offer)
    return offer


def open_manual_offer_invoice(offer: ManualBillingOffer) -> ManualBillingOffer:
    if offer.status == ManualBillingOffer.Status.PAID:
        return offer
    if offer.status == ManualBillingOffer.Status.VOID:
        return offer
    if not stripe_configured():
        offer.status = ManualBillingOffer.Status.OPEN
        offer.save(update_fields=["status", "updated_at"])
        return offer

    profile = offer.profile or _get_or_create_profile(offer.student)
    if offer.profile_id != profile.id:
        offer.profile = profile
        offer.save(update_fields=["profile", "updated_at"])

    customer_id = _ensure_stripe_customer(profile)
    stripe = get_stripe_client()
    currency = (offer.currency or "SAR").lower()
    price_full = (getattr(settings, "STRIPE_PRICE_GOLD_FULL", "") or "").strip()

    if offer.stripe_invoice_id:
        inv = stripe.Invoice.retrieve(offer.stripe_invoice_id)
        offer.hosted_invoice_url = inv.get("hosted_invoice_url") or offer.hosted_invoice_url
        if inv.get("status") == "paid":
            return mark_manual_offer_paid(offer, stripe_invoice=inv)
        if inv.get("status") == "draft":
            inv = stripe.Invoice.finalize_invoice(inv.id)
        offer.status = ManualBillingOffer.Status.OPEN
        offer.hosted_invoice_url = inv.get("hosted_invoice_url") or ""
        offer.save(update_fields=["status", "hosted_invoice_url", "updated_at"])
        return offer

    meta = {
        "maram_student_id": str(offer.student_id),
        "maram_offer_id": str(offer.id),
        "maram_offer_kind": offer.kind,
    }
    if offer.kind == ManualBillingOffer.Kind.FULL_CASH and price_full:
        create_invoice_item_with_price(
            stripe,
            customer_id=customer_id,
            price_id=price_full,
            metadata={**meta, "maram_lookup": LOOKUP_GOLD_FULL},
        )
    else:
        stripe.InvoiceItem.create(
            customer=customer_id,
            currency=currency,
            amount=sar_to_minor_units(offer.amount),
            description=offer.title,
            metadata=meta,
        )

    today = timezone.localdate()
    days = 1
    if offer.due_date and offer.due_date > today:
        days = max((offer.due_date - today).days, 1)
    inv = stripe.Invoice.create(
        customer=customer_id,
        collection_method="send_invoice",
        days_until_due=days,
        metadata=meta,
        pending_invoice_items_behavior="include",
    )
    if inv.get("status") == "draft":
        inv = stripe.Invoice.finalize_invoice(inv.id)
    try:
        stripe.Invoice.send_invoice(inv.id)
        inv = stripe.Invoice.retrieve(inv.id)
    except Exception:
        pass

    offer.stripe_invoice_id = inv.id
    offer.hosted_invoice_url = inv.get("hosted_invoice_url") or ""
    offer.status = ManualBillingOffer.Status.OPEN
    offer.save(
        update_fields=[
            "stripe_invoice_id",
            "hosted_invoice_url",
            "status",
            "updated_at",
        ]
    )
    return offer


@transaction.atomic
def mark_manual_offer_paid(
    offer: ManualBillingOffer, *, stripe_invoice=None, reference: str = "", actor=None
) -> ManualBillingOffer:
    if offer.status == ManualBillingOffer.Status.PAID:
        return offer

    now = timezone.now()
    student = offer.student
    today = timezone.localdate()
    days = int((getattr(settings, "SUBSCRIPTION_DAYS", {}) or {}).get("gold", 365))

    sub = (
        student.subscriptions.filter(end_date__gte=today)
        .order_by("-end_date")
        .first()
    )
    if offer.kind == ManualBillingOffer.Kind.FULL_CASH:
        if sub:
            sub.end_date = max(sub.end_date, today + timedelta(days=days))
            sub.plan = Subscription.Plan.GOLD
            sub.save(update_fields=["end_date", "plan"])
        else:
            sub = Subscription.objects.create(
                student=student,
                plan=Subscription.Plan.GOLD,
                start_date=today,
                end_date=today + timedelta(days=days),
            )
        # Full cash settles the gold plan — mark installments void if any unpaid.
        profile = offer.profile or StudentBillingProfile.objects.filter(student=student).first()
        if profile:
            profile.installment_1_paid_at = profile.installment_1_paid_at or now
            profile.installment_2_paid_at = profile.installment_2_paid_at or now
            profile.installment_3_paid_at = profile.installment_3_paid_at or now
            profile.content_unlock_frozen = False
            profile.content_unlock_frozen_at = None
            profile.save()
            InstallmentInvoice.objects.filter(profile=profile).exclude(
                status=InstallmentInvoice.Status.PAID
            ).update(status=InstallmentInvoice.Status.VOID)
    else:
        # Partial products: keep/create a short gold window so content gates work if needed.
        if not sub:
            sub = Subscription.objects.create(
                student=student,
                plan=Subscription.Plan.GOLD,
                start_date=today,
                end_date=today + timedelta(days=max(days // 4, 30)),
            )

    if not student.is_active:
        student.is_active = True
        student.save(update_fields=["is_active"])

    ref = reference or offer.stripe_invoice_id or f"OFFER-{offer.id}"
    payment = Payment.objects.create(
        subscription=sub,
        student=student,
        plan=Subscription.Plan.GOLD,
        method=Payment.Method.STRIPE if stripe_invoice else Payment.Method.MANUAL,
        amount=offer.amount,
        status=Payment.Status.SUCCESS,
        gateway_reference=str(ref)[:120],
        paid_at=now,
    )
    offer.status = ManualBillingOffer.Status.PAID
    offer.paid_at = now
    offer.payment = payment
    if stripe_invoice:
        offer.stripe_invoice_id = stripe_invoice.get("id") or offer.stripe_invoice_id
        offer.hosted_invoice_url = (
            stripe_invoice.get("hosted_invoice_url") or offer.hosted_invoice_url
        )
    offer.save()

    if actor is not None:
        AdminAuditLog.objects.create(
            actor=actor,
            action="mark_manual_offer_paid",
            detail={"offer_id": offer.id, "student": student.id, "amount": str(offer.amount)},
        )
    return offer


def handle_stripe_offer_paid(invoice: dict) -> ManualBillingOffer | None:
    meta = invoice.get("metadata") or {}
    offer_id = meta.get("maram_offer_id")
    stripe_id = invoice.get("id") or ""
    offer = None
    if offer_id and str(offer_id).isdigit():
        offer = ManualBillingOffer.objects.filter(id=int(offer_id)).first()
    if offer is None and stripe_id:
        offer = ManualBillingOffer.objects.filter(stripe_invoice_id=stripe_id).first()
    if offer is None:
        return None
    return mark_manual_offer_paid(offer, stripe_invoice=invoice, reference=stripe_id)


def create_full_cash_for_student(*, student, actor=None) -> ManualBillingOffer:
    """Path B helper."""
    return create_manual_offer(
        student=student,
        actor=actor or student,
        kind=ManualBillingOffer.Kind.FULL_CASH,
        amount=gold_full_amount(),
        title=KIND_DEFAULT_TITLES[ManualBillingOffer.Kind.FULL_CASH],
        open_now=True,
    )
