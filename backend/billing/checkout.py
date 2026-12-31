"""Stripe Checkout Sessions. The success URL never activates a subscription."""

from __future__ import annotations

from django.conf import settings

from billing.models import CheckoutAttempt
from billing.plan_engine import money, quote_for, season_closed
from billing.stripe_catalog import get_stripe_client, sar_to_minor_units, stripe_configured


class CheckoutError(Exception):
    def __init__(self, detail, status=400):
        super().__init__(detail)
        self.detail = detail
        self.status = status


def _origin(request) -> str:
    origin = (request.headers.get("Origin") or "").rstrip("/")
    if origin:
        return origin
    return (getattr(settings, "SITE_URL", "") or "https://maramedu.com").rstrip("/")


def resolve_charge(user, pay_kind: str, diamond_offer=None) -> dict:
    if season_closed(user):
        raise CheckoutError("انتهى موسم التحصيلي", 403)
    quote = quote_for(user)
    if diamond_offer is not None:
        if diamond_offer.status != diamond_offer.Status.SENT:
            raise CheckoutError("رابط الدفع مقفول", 403)
        if pay_kind == "full":
            amount = money(diamond_offer.full_price)
            original = money(diamond_offer.list_price)
            numbers = list(range(1, len(diamond_offer.installment_amounts or []) + 1))
        else:
            amounts = diamond_offer.installment_amounts or []
            if not amounts:
                raise CheckoutError("الخطة الماسية غير مكتملة", 400)
            amount = money(amounts[0])
            original = amount
            numbers = [1]
            pay_kind = "installment"
        return {
            "pay_kind": pay_kind,
            "amount": amount,
            "original_amount": original,
            "numbers": numbers,
            "plan_version": diamond_offer.plan_version.version,
            "diamond_offer": diamond_offer,
        }

    options = quote["options"]
    if pay_kind in ("full", "full_cash", "once"):
        option = options["full"]
        if not option["available"]:
            raise CheckoutError("الدفع الكامل غير متاح. ادفع المتبقي فقط.", 400)
        return {
            "pay_kind": "full",
            "amount": money(option["amount"]),
            "original_amount": money(option["list_amount"]),
            "numbers": [],
            "plan_version": quote["plan_version"],
            "diamond_offer": None,
        }
    if pay_kind == "remaining":
        option = options["remaining"]
        if not option["available"]:
            raise CheckoutError("خصم تسديد الباقي غير متاح الآن.", 400)
        return {
            "pay_kind": "remaining",
            "amount": money(option["amount"]),
            "original_amount": money(option["list_amount"]),
            "numbers": [],
            "plan_version": quote["plan_version"],
            "diamond_offer": None,
        }
    option = options["installment"]
    if not option["available"]:
        raise CheckoutError("لا يوجد قسط مستحق الآن.", 400)
    return {
        "pay_kind": "installment",
        "amount": money(option["amount"]),
        "original_amount": money(option["amount"]),
        "numbers": option["numbers"],
        "plan_version": quote["plan_version"],
        "diamond_offer": None,
    }


def start_checkout(request, user, pay_kind: str, diamond_offer=None) -> CheckoutAttempt:
    if not stripe_configured():
        raise CheckoutError("الدفع غير متاح الآن. حاول بعد قليل.", 503)
    from billing.models import StudentBillingProfile
    from billing.plan_engine import sync_unlocked_installments

    profile = StudentBillingProfile.objects.filter(student=user).first()
    if profile is not None and diamond_offer is None:
        sync_unlocked_installments(profile)
    charge = resolve_charge(user, pay_kind, diamond_offer)
    origin = _origin(request)
    stripe = get_stripe_client()
    session = stripe.checkout.Session.create(
        mode="payment",
        success_url=f"{origin}/subscription?payment=success&session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/subscription?payment=cancel",
        client_reference_id=str(user.id),
        customer_email=user.email or None,
        line_items=[
            {
                "quantity": 1,
                "price_data": {
                    "currency": "sar",
                    "unit_amount": sar_to_minor_units(charge["amount"]),
                    "product_data": {"name": "اشتراك مرام التحصيلي"},
                },
            }
        ],
        metadata={
            "student_id": str(user.id),
            "pay_kind": charge["pay_kind"],
            "amount": str(charge["amount"]),
            "plan_version": str(charge["plan_version"]),
            "installment_numbers": ",".join(str(n) for n in charge["numbers"]),
            "diamond_offer_id": str(charge["diamond_offer"].id) if charge["diamond_offer"] else "",
        },
    )
    return CheckoutAttempt.objects.create(
        student=user,
        session_id=session.id,
        pay_kind=charge["pay_kind"],
        amount=charge["amount"],
        original_amount=charge["original_amount"],
        plan_version=charge["plan_version"],
        installment_numbers=charge["numbers"],
        diamond_offer=charge["diamond_offer"],
    ), session.url


def session_is_test(session: dict) -> bool:
    live = session.get("livemode")
    if live is True or str(live).lower() in ("true", "1"):
        return False
    return True


def confirm_checkout_session(session: dict):
    """Called from the Stripe webhook only."""
    from billing.models import DiamondOffer, Payment
    from billing.settlement import mark_attempt_paid, settle_confirmed_payment

    session_id = session.get("id") or ""
    attempt = CheckoutAttempt.objects.filter(session_id=session_id).select_related("student").first()
    if attempt is None:
        return None
    if attempt.status == CheckoutAttempt.Status.PAID:
        return attempt
    if session.get("payment_status") not in ("paid", "no_payment_required"):
        return attempt
    paid_minor = session.get("amount_total")
    if paid_minor is not None and int(paid_minor) != sar_to_minor_units(attempt.amount):
        attempt.status = CheckoutAttempt.Status.REVIEW
        attempt.save(update_fields=["status"])
        return attempt
    offer = attempt.diamond_offer
    if offer and offer.status == DiamondOffer.Status.CANCELLED:
        settle_confirmed_payment(
            attempt.student,
            pay_kind=attempt.pay_kind,
            amount=attempt.amount,
            original_amount=attempt.original_amount,
            installment_numbers=attempt.installment_numbers,
            reference=session_id,
            method=Payment.Method.STRIPE,
            diamond_offer=offer,
            is_test=session_is_test(session),
        )
        attempt.status = CheckoutAttempt.Status.REVIEW
        attempt.save(update_fields=["status"])
        return attempt
    payment = settle_confirmed_payment(
        attempt.student,
        pay_kind=attempt.pay_kind,
        amount=attempt.amount,
        original_amount=attempt.original_amount,
        installment_numbers=attempt.installment_numbers,
        reference=session_id,
        method=Payment.Method.STRIPE,
        diamond_offer=offer,
        is_test=session_is_test(session),
    )
    mark_attempt_paid(attempt, payment)
    return attempt
