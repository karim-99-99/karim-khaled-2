from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from core.models import AdminAuditLog
from core.permissions import IsAdmin
from .models import Payment, Subscription
from .serializers import PaymentSerializer, SubscriptionSerializer

PLAN_LABELS = {"silver": "الباقة الفضية", "gold": "الباقة الذهبية"}
PLAN_LABELS_EN = {"silver": "Silver", "gold": "Gold"}
DEFAULT_PLAN_DAYS = {"silver": 365, "gold": 365}
# Public methods students may choose when payments are re-enabled (bank/card only).
# Apple Pay is collected on the Stripe hosted invoice as a card wallet.
ALLOWED_STUDENT_PAYMENT_METHODS = {"card", "apple_pay"}
PAYMENTS_COMING_SOON_DETAIL = "جاري تفعيل هذه الخاصية قريباً"


def student_payments_enabled() -> bool:
    return bool(getattr(settings, "STUDENT_PAYMENTS_ENABLED", False))


def payments_coming_soon_response():
    return Response(
        {
            "detail": PAYMENTS_COMING_SOON_DETAIL,
            "payments_enabled": False,
            "code": "payments_coming_soon",
        },
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def plan_days_map() -> dict:
    configured = getattr(settings, "SUBSCRIPTION_DAYS", None) or DEFAULT_PLAN_DAYS
    return {plan: int(configured.get(plan, DEFAULT_PLAN_DAYS[plan])) for plan in PLAN_LABELS}


def plan_price(plan) -> Decimal:
    raw = (getattr(settings, "SUBSCRIPTION_PRICES", {}) or {}).get(plan, "0")
    try:
        return Decimal(str(raw)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def successful_purchase_events(user):
    """Paid orders the browser can report as a GTM purchase event."""
    if user is None or not getattr(user, "is_authenticated", False):
        return []
    currency = getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR")
    rows = (
        Payment.objects.filter(student=user, status=Payment.Status.SUCCESS)
        .exclude(method=Payment.Method.TRIAL)
        .exclude(amount__lte=0)
        .order_by("-paid_at", "-id")[:20]
    )
    events = []
    for payment in rows:
        events.append(
            {
                "transaction_id": str(payment.id),
                "value": float(payment.amount),
                "currency": currency,
                "plan": payment.plan,
                "plan_name": PLAN_LABELS.get(payment.plan, payment.plan),
                "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
            }
        )
    return events


def purchase_event_payload(payment):
    if payment is None:
        return None
    return {
        "transaction_id": str(payment.id),
        "value": float(payment.amount),
        "currency": getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR"),
        "plan": payment.plan,
        "plan_name": PLAN_LABELS.get(payment.plan, payment.plan),
        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
    }


def plan_catalog():
    """Public price list: what the student pays, in which currency, for how long."""
    from billing.stripe_catalog import (
        gold_installment_amount,
        public_gold_billing_info,
    )

    currency = getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR")
    gold_billing = public_gold_billing_info()
    from billing.plan_engine import current_plan, plan_payload

    snapshot = plan_payload(current_plan())
    out = []
    for plan, days in plan_days_map().items():
        row = {
            "id": plan,
            "label": PLAN_LABELS[plan],
            "label_en": PLAN_LABELS_EN[plan],
            "price": str(plan_price(plan)),
            "currency": currency,
            "auto_renew": False,
            "live_classes": plan in Subscription.LIVE_PLANS,
            "available": plan != "silver",
            "coming_soon": plan == "silver",
        }
        if plan == "gold":
            gold_row = snapshot["installments"][0] if snapshot["installments"] else {}
            row["price"] = snapshot["gold_price"]
            row["full_price"] = snapshot["gold_full_price"]
            row["full_saving"] = snapshot["gold_full_saving"]
            row["discount_percent"] = snapshot["discount_percent"]
            row["installment_amount"] = gold_row.get("amount") or str(gold_installment_amount())
            row["installment_count"] = snapshot["installment_count"]
            row["installments"] = snapshot["installments"]
            row["season_end"] = snapshot["season_end"]
            later = snapshot["later_due_dates"]
            row["installment_2_due"] = later[0] if len(later) > 0 else None
            row["installment_3_due"] = later[1] if len(later) > 1 else None
            row["collection_mode"] = gold_billing["collection_mode"]
        if plan == "silver":
            row["price"] = str(plan_price(plan))
        out.append(row)
    return out


@api_view(["GET"])
@permission_classes([AllowAny])
def subscription_plans(request):
    from billing.plan_engine import plan_payload
    from billing.stripe_catalog import public_gold_billing_info

    return Response(
        {
            "currency": getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR"),
            "auto_renew": False,
            "plans": plan_catalog(),
            "gold_billing": public_gold_billing_info(),
            "plan": plan_payload(),
            "payments_enabled": student_payments_enabled(),
            "payments_message": (
                None if student_payments_enabled() else PAYMENTS_COMING_SOON_DETAIL
            ),
            "payment_methods": sorted(ALLOWED_STUDENT_PAYMENT_METHODS),
        }
    )


def _activate(student, plan, method="card", reference="", amount=0):
    """Create/extend a subscription and log a successful payment."""
    today = timezone.now().date()
    current = student.subscriptions.filter(end_date__gte=today).order_by("-end_date").first()
    start = current.end_date if current else today
    end = start + timedelta(days=plan_days_map().get(plan, 365))
    sub = Subscription.objects.create(
        student=student, plan=plan, start_date=today, end_date=end
    )
    Payment.objects.create(
        subscription=sub,
        student=student,
        plan=plan,
        method=method,
        amount=amount,
        status=Payment.Status.SUCCESS,
        gateway_reference=reference,
        paid_at=timezone.now(),
    )
    return sub


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_subscription(request):
    from billing.trial import billing_payload

    from billing.plan_engine import access_message, quote_for, sync_unlocked_installments

    today = timezone.now().date()
    profile = getattr(request.user, "billing_profile", None)
    if profile is None:
        from billing.models import StudentBillingProfile

        profile = StudentBillingProfile.objects.filter(student=request.user).first()
    if getattr(request.user, "is_student", False):
        from billing.settlement import _ensure_rows, _profile

        profile = _profile(request.user)
        _ensure_rows(profile)
        sync_unlocked_installments(profile)
    sub = (
        request.user.subscriptions.filter(end_date__gte=today)
        .order_by("-end_date")
        .first()
    )
    billing = billing_payload(request.user)
    if billing is not None:
        billing.update(access_message(request.user))
        billing["quote"] = quote_for(request.user)
    payments = {
        "payments_enabled": student_payments_enabled(),
        "payments_message": (
            None if student_payments_enabled() else PAYMENTS_COMING_SOON_DETAIL
        ),
        "payment_methods": sorted(ALLOWED_STUDENT_PAYMENT_METHODS),
        "successful_payments": successful_purchase_events(request.user),
    }
    if not sub:
        return Response(
            {"active": False, "subscription": None, "billing": billing, **payments}
        )
    return Response(
        {
            "active": True,
            "subscription": SubscriptionSerializer(sub).data,
            "billing": billing,
            **payments,
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkout(request):
    """
    Checkout:
    - disabled by default (STUDENT_PAYMENTS_ENABLED) → coming-soon message
    - gold + pay_mode=full → Path B full-cash invoice/offer (990)
    - otherwise legacy DEV auto-activate until live keys are used broadly
    """
    from billing.checkout import CheckoutError, start_checkout
    from billing.models import DiamondOffer
    from billing.trial import billing_payload

    plan = request.data.get("plan", "gold")
    if plan == "silver":
        return Response(
            {"detail": "الباقة الفضية غير متاحة للدفع حالياً"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if request.data.get("amount") not in (None, ""):
        return Response(
            {"detail": "المبلغ يُحسب على السيرفر"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not student_payments_enabled():
        return payments_coming_soon_response()

    method = (request.data.get("method") or "card").strip()
    if method not in ALLOWED_STUDENT_PAYMENT_METHODS:
        return Response(
            {"detail": "الدفع متاح بالبطاقة أو Apple Pay"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if plan == "silver":
        return Response(
            {"detail": "الباقة الفضية غير متاحة للدفع حالياً"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if plan not in ("gold", "diamond"):
        return Response({"detail": "باقة غير صحيحة"}, status=status.HTTP_400_BAD_REQUEST)

    pay_mode = (request.data.get("pay_mode") or request.data.get("mode") or "installment").strip()
    offer = None
    offer_id = request.data.get("diamond_offer_id")
    if plan == "diamond" or offer_id:
        offer = (
            DiamondOffer.objects.filter(student=request.user, status=DiamondOffer.Status.SENT)
            .order_by("-id")
            .first()
        )
        if offer is None:
            return Response({"detail": "لا توجد خطة مخصصة"}, status=400)
    try:
        attempt, pay_url = start_checkout(request, request.user, pay_mode or "installment", offer)
    except CheckoutError as exc:
        return Response({"detail": exc.detail}, status=exc.status)
    billing = billing_payload(request.user)
    return Response(
        {
            "status": "checkout",
            "pay_url": pay_url,
            "session_id": attempt.session_id,
            "amount": str(attempt.amount),
            "billing": billing,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_grant_subscription(request, user_id):
    """
    Admin activates a student's account for a custom duration (in days). Extends
    any current subscription and enables login if it was pending.
    """
    from accounts.models import User

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=status.HTTP_404_NOT_FOUND)

    try:
        days = int(request.data.get("days", 30))
    except (TypeError, ValueError):
        days = 30
    if days <= 0:
        return Response({"detail": "مدة غير صحيحة"}, status=status.HTTP_400_BAD_REQUEST)

    # Admin grants give full access, so they are recorded as the gold tier.
    plan = Subscription.Plan.GOLD

    today = timezone.now().date()
    current = (
        student.subscriptions.filter(end_date__gte=today).order_by("-end_date").first()
    )
    start = current.end_date if current else today
    end = start + timedelta(days=days)
    if current:
        current.plan = plan
        current.end_date = end
        current.save(update_fields=["plan", "end_date"])
        sub = current
    else:
        sub = Subscription.objects.create(
            student=student, plan=plan, start_date=today, end_date=end
        )
    if not student.is_active:
        student.is_active = True
        student.save(update_fields=["is_active"])
    AdminAuditLog.objects.create(
        actor=request.user,
        action="grant_subscription",
        detail={"student": student.id, "days": days, "end": str(end)},
    )
    return Response(
        {"status": "granted", "subscription": SubscriptionSerializer(sub).data},
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def request_my_free_trial(request):
    """
    Student presses «تفعيل الأسبوع المجاني».
    Activates the free week immediately (first lesson per subject) and returns
    billing so the client can send them to the home page.
    """
    from billing.trial import billing_payload, student_self_activate_free_trial

    if not getattr(request.user, "is_student", False):
        return Response({"detail": "التفعيل متاح للطلبة فقط"}, status=status.HTTP_403_FORBIDDEN)
    if not getattr(request.user, "profile_complete", False):
        return Response(
            {"detail": "أكمل بياناتك قبل تفعيل الأسبوع المجاني"},
            status=status.HTTP_403_FORBIDDEN,
        )
    from billing.plan_engine import season_closed

    if season_closed(request.user):
        return Response({"detail": "انتهى موسم التحصيلي"}, status=status.HTTP_403_FORBIDDEN)

    try:
        profile, sub = student_self_activate_free_trial(
            student=request.user, actor=request.user
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {
            "status": "trial_activated",
            "message": "تم تفعيل الأسبوع المجاني",
            "subscription": SubscriptionSerializer(sub).data,
            "billing": billing_payload(request.user),
            "profile_id": profile.id,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_activate_trial(request, user_id):
    """
    Start or update the free trial for a chosen window and billing path:
    - start_date + end_date (Asia/Riyadh calendar days), or days=7|10 from today
    - no admin notes → cohort semi-automatic (dues: end of trial, 1 Mar, 1 Apr)
    - has admin notes → manual path (exception kind required)
    Re-posting with new dates lengthens/shortens an existing trial.
    """
    from accounts.models import User
    from billing.trial import activate_free_trial, billing_payload

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=status.HTTP_404_NOT_FOUND)

    raw_days = request.data.get("days", None)
    days = None
    if raw_days is not None and str(raw_days).strip() != "":
        try:
            days = int(raw_days)
        except (TypeError, ValueError):
            days = 7

    has_notes = bool(request.data.get("has_admin_notes"))
    exception_kind = request.data.get("exception_kind") or ""
    admin_notes = request.data.get("admin_notes") or ""
    start_date = request.data.get("start_date") or request.data.get("trial_start")
    end_date = request.data.get("end_date") or request.data.get("trial_end")

    try:
        profile, sub = activate_free_trial(
            student=student,
            actor=request.user,
            days=days,
            has_admin_notes=has_notes,
            exception_kind=exception_kind,
            admin_notes=admin_notes,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {
            "status": "trial_activated",
            "subscription": SubscriptionSerializer(sub).data,
            "billing": billing_payload(student),
            "profile_id": profile.id,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_cancel_trial(request, user_id):
    """Admin cancels an active free week; student loses trial content access."""
    from accounts.models import User
    from billing.trial import billing_payload, cancel_free_trial

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=status.HTTP_404_NOT_FOUND)

    try:
        profile = cancel_free_trial(student=student, actor=request.user)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {
            "status": "trial_cancelled",
            "billing": billing_payload(student),
            "profile_id": profile.id,
        },
        status=200,
    )


class AdminSubscriptionViewSet(viewsets.ModelViewSet):
    queryset = Subscription.objects.select_related("student").all()
    serializer_class = SubscriptionSerializer
    permission_classes = [IsAdmin]

    def perform_create(self, serializer):
        sub = serializer.save()
        AdminAuditLog.objects.create(
            actor=self.request.user,
            action="manual_activate_subscription",
            detail={"student": sub.student_id, "plan": sub.plan},
        )


class AdminPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Payment.objects.select_related("student").filter(student__is_test_student=False)
    serializer_class = PaymentSerializer
    permission_classes = [IsAdmin]
    pagination_class = None


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def open_my_installment(request):
    """
    Student opens (or refreshes) a payable Stripe invoice link for an installment.
    Body: { "number": 1|2|3 }  — default next unpaid due/open row.
    """
    from billing.invoices import open_installment_invoice
    from billing.models import InstallmentInvoice, StudentBillingProfile
    from billing.trial import billing_payload

    if not student_payments_enabled():
        return payments_coming_soon_response()

    profile = StudentBillingProfile.objects.filter(student=request.user).first()
    if not profile:
        return Response(
            {"detail": "لا توجد خطة أقساط — فعّل التجربة من الإدارة أولاً"},
            status=status.HTTP_404_NOT_FOUND,
        )
    if profile.billing_mode != StudentBillingProfile.BillingMode.COHORT_AUTO:
        return Response(
            {
                "detail": "حسابك عليه ملاحظات من الإدارة — تواصل معهم لرابط الدفع",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    number = request.data.get("number")
    row = None
    if number is not None:
        try:
            number = int(number)
        except (TypeError, ValueError):
            return Response({"detail": "رقم قسط غير صالح"}, status=400)
        row = profile.installments.filter(number=number).first()
    if row is None:
        row = (
            profile.installments.exclude(status=InstallmentInvoice.Status.PAID)
            .exclude(status=InstallmentInvoice.Status.VOID)
            .order_by("number")
            .first()
        )
    if row is None:
        return Response({"detail": "لا توجد أقساط مستحقة"}, status=404)

    try:
        open_installment_invoice(row, force=True)
    except Exception as exc:
        return Response(
            {
                "detail": "تعذّر إنشاء فاتورة Stripe. تأكد من مفاتيح Test أو حاول لاحقاً.",
                "error": str(exc),
                "billing": billing_payload(request.user),
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    row.refresh_from_db()
    payload = billing_payload(request.user)
    if not row.hosted_invoice_url:
        return Response(
            {
                "detail": "Stripe غير مُعد بعد — القسط مجدول محلياً. أضف المفاتيح ثم أعد المحاولة.",
                "billing": payload,
                "installment": {
                    "number": row.number,
                    "status": row.status,
                    "due_date": row.due_date.isoformat(),
                },
            },
            status=status.HTTP_200_OK,
        )
    return Response(
        {
            "status": "ok",
            "pay_url": row.hosted_invoice_url,
            "billing": payload,
        }
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_issue_due_installments(request):
    from billing.invoices import issue_due_installments

    force = bool(request.data.get("force_all_open"))
    result = issue_due_installments(force_all_open=force)
    return Response(result)


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_set_custom_installments(request, user_id):
    """Path C: custom 3 due dates (+ optional amounts) for a student."""
    from accounts.models import User
    from billing.manual_offers import set_custom_installment_schedule
    from billing.trial import billing_payload

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    try:
        profile = set_custom_installment_schedule(
            student=student,
            actor=request.user,
            due1=request.data.get("due1") or request.data.get("installment_1_due"),
            due2=request.data.get("due2") or request.data.get("installment_2_due"),
            due3=request.data.get("due3") or request.data.get("installment_3_due"),
            amount1=request.data.get("amount1"),
            amount2=request.data.get("amount2"),
            amount3=request.data.get("amount3"),
            admin_notes=request.data.get("admin_notes") or "",
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response(
        {
            "status": "custom_installments_set",
            "profile_id": profile.id,
            "billing": billing_payload(student),
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_create_billing_offer(request, user_id):
    """Paths B/D/E/F/G: create a manual one-off offer and optionally open Stripe invoice."""
    from accounts.models import User
    from billing.manual_offers import create_manual_offer
    from billing.trial import billing_payload

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    try:
        offer = create_manual_offer(
            student=student,
            actor=request.user,
            kind=(request.data.get("kind") or "").strip(),
            amount=request.data.get("amount"),
            title=request.data.get("title") or "",
            description=request.data.get("description") or "",
            due_date=request.data.get("due_date"),
            open_now=bool(request.data.get("open_now", True)),
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response(
        {
            "status": "offer_created",
            "offer_id": offer.id,
            "pay_url": offer.hosted_invoice_url or "",
            "billing": billing_payload(student),
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_mark_offer_paid(request, user_id, offer_id):
    from accounts.models import User
    from billing.manual_offers import mark_manual_offer_paid
    from billing.models import ManualBillingOffer
    from billing.trial import billing_payload

    student = User.objects.filter(id=user_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    offer = ManualBillingOffer.objects.filter(id=offer_id, student=student).first()
    if not offer:
        return Response({"detail": "العرض غير موجود"}, status=404)
    if not request.data.get("confirmed"):
        return Response({"detail": "أكد تعليم العرض كمدفوع"}, status=400)
    method = (request.data.get("method") or "").strip()
    if method not in ("transfer", "cash"):
        return Response({"detail": "اختار طريقة الدفع: تحويل أو كاش"}, status=400)
    mark_manual_offer_paid(offer, actor=request.user, reference=request.data.get("reference") or method)
    return Response({"status": "offer_paid", "billing": billing_payload(student)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def open_my_offer(request):
    """Student opens pay link for a manual offer."""
    from billing.manual_offers import open_manual_offer_invoice
    from billing.models import ManualBillingOffer
    from billing.trial import billing_payload

    if not student_payments_enabled():
        return payments_coming_soon_response()

    offer_id = request.data.get("offer_id") or request.data.get("id")
    try:
        offer_id = int(offer_id)
    except (TypeError, ValueError):
        return Response({"detail": "معرف العرض غير صالح"}, status=400)
    offer = ManualBillingOffer.objects.filter(id=offer_id, student=request.user).first()
    if not offer:
        return Response({"detail": "العرض غير موجود"}, status=404)
    try:
        open_manual_offer_invoice(offer)
    except Exception as exc:
        return Response(
            {
                "detail": "تعذّر فتح فاتورة Stripe",
                "error": str(exc),
                "billing": billing_payload(request.user),
            },
            status=503,
        )
    offer.refresh_from_db()
    return Response(
        {
            "status": "ok",
            "pay_url": offer.hosted_invoice_url or "",
            "billing": billing_payload(request.user),
        }
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def stripe_webhook(request):
    """
    Stripe webhook endpoint. Verifies signature when STRIPE_WEBHOOK_SECRET is set.
    Handles invoice.paid for cohort installments.
    """
    from billing.invoices import handle_stripe_invoice_paid
    from billing.stripe_catalog import get_stripe_client, stripe_configured

    payload = request.body
    sig = request.META.get("HTTP_STRIPE_SIGNATURE", "")
    secret = (getattr(settings, "STRIPE_WEBHOOK_SECRET", "") or "").strip()

    if not stripe_configured():
        return Response({"detail": "stripe not configured"}, status=503)

    stripe = get_stripe_client()
    try:
        if secret:
            event = stripe.Webhook.construct_event(payload, sig, secret)
        else:
            # Local/dev without webhook secret: parse JSON (not for production).
            import json

            event = json.loads(payload.decode("utf-8"))
    except Exception as exc:
        return Response({"detail": f"invalid payload: {exc}"}, status=400)

    etype = event.get("type") if isinstance(event, dict) else getattr(event, "type", "")
    data_obj = (
        event["data"]["object"]
        if isinstance(event, dict)
        else event.data.object
    )
    if hasattr(data_obj, "to_dict"):
        data_obj = data_obj.to_dict()

    handled_inst = None
    handled_offer = None
    checkout_id = None
    if etype == "invoice.paid":
        from billing.manual_offers import handle_stripe_offer_paid

        handled_inst = handle_stripe_invoice_paid(data_obj)
        if handled_inst is None:
            handled_offer = handle_stripe_offer_paid(data_obj)
    elif etype == "checkout.session.completed":
        from billing.checkout import confirm_checkout_session

        attempt = confirm_checkout_session(data_obj if isinstance(data_obj, dict) else {})
        checkout_id = attempt.id if attempt else None

    return Response(
        {
            "received": True,
            "type": etype,
            "installment_id": handled_inst.id if handled_inst else None,
            "offer_id": handled_offer.id if handled_offer else None,
            "checkout_id": checkout_id,
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payment_status(request):
    """Read-only. Typing the success URL does not mark a payment paid."""
    from billing.models import CheckoutAttempt
    from billing.plan_engine import access_message
    from billing.trial import billing_payload

    session_id = (request.query_params.get("session_id") or "").strip()
    attempt = None
    if session_id:
        attempt = CheckoutAttempt.objects.filter(
            session_id=session_id, student=request.user
        ).first()
    billing = billing_payload(request.user) or {}
    billing.update(access_message(request.user))
    paid = bool(attempt and attempt.status == "paid")
    return Response(
        {
            "paid": paid,
            "status": attempt.status if attempt else "missing",
            "amount": str(attempt.amount) if attempt else None,
            "access_message": billing.get("access_message") or "",
            "access_until": billing.get("access_until"),
            "billing": billing,
        }
    )
