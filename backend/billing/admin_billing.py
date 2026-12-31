"""Admin payment-plan, diamond, manual payment, and date tools."""

from datetime import date, timedelta

from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.models import User
from billing.clock import billing_today
from billing.models import (
    DiamondOffer,
    InstallmentInvoice,
    Payment,
    StudentBillingProfile,
    StudentPlanLock,
)
from billing.plan_engine import (
    ALL_SUBJECTS,
    active_lock,
    any_installment_paid,
    current_plan,
    diamond_quote,
    money,
    plan_payload,
    preview_plan,
    quote_for,
    save_new_plan,
    season_end_for,
)
from billing.settlement import settle_confirmed_payment, undo_payment
from core.models import AdminAuditLog
from core.permissions import IsAdmin
from rest_framework.permissions import IsAuthenticated


def _student(user_id):
    return User.objects.filter(id=user_id, role=User.Role.STUDENT).first()


@api_view(["GET", "POST"])
@permission_classes([IsAdmin])
def admin_payment_plan(request):
    if request.method == "GET":
        plan = current_plan()
        return Response({"plan": plan_payload(plan), "preview": preview_plan(plan_payload(plan))})
    if request.data.get("preview"):
        return Response({"preview": preview_plan(request.data)})
    try:
        plan = save_new_plan(
            installment_count=request.data.get("installment_count"),
            later_due_dates=request.data.get("later_due_dates") or [],
            discount_percent=request.data.get("discount_percent"),
            season_end=request.data.get("season_end"),
            gold_price=request.data.get("gold_price"),
            biology_price=request.data.get("biology_price"),
            four_subject_price=request.data.get("four_subject_price"),
            actor=request.user,
            note=request.data.get("note") or "",
        )
    except (ValueError, TypeError) as exc:
        return Response({"detail": str(exc)}, status=400)
    AdminAuditLog.objects.create(
        actor=request.user,
        action="save_payment_plan",
        detail={"version": plan.version},
    )
    return Response({"plan": plan_payload(plan)}, status=201)


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_send_diamond(request, user_id):
    student = _student(user_id)
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    subjects = [s for s in (request.data.get("subjects") or []) if s in ALL_SUBJECTS]
    if not subjects:
        return Response({"detail": "اختر مادة واحدة على الأقل"}, status=400)
    quote = diamond_quote(subjects)
    paid_gold = money(0)
    profile = StudentBillingProfile.objects.filter(student=student).first()
    if profile and any_installment_paid(profile):
        paid_gold = money(
            sum(
                (
                    row.amount
                    for row in profile.installments.filter(status=InstallmentInvoice.Status.PAID)
                ),
                money(0),
            )
        )
    deduct = request.data.get("deduct_paid", True)
    credit = paid_gold if deduct else money(0)
    from billing.plan_engine import discount_amount

    list_price = money(quote["price"])
    # Credit comes off the first installment, then the next. Discount applies after credit.
    due_now = money(max(list_price - credit, money(0)))
    left = credit
    adjusted = []
    for amount in [money(a) for a in quote["installments"]]:
        if left <= 0:
            adjusted.append(amount)
            continue
        take = min(amount, left)
        adjusted.append(money(amount - take))
        left = money(left - take)
    full_after_credit = discount_amount(due_now, quote["discount_percent"])
    offer = DiamondOffer.objects.create(
        student=student,
        subjects=subjects,
        list_price=list_price,
        installment_amounts=[str(a) for a in adjusted],
        full_price=full_after_credit,
        plan_version=current_plan(),
        credit_amount=credit,
        created_by=request.user,
    )
    AdminAuditLog.objects.create(
        actor=request.user,
        action="send_diamond",
        detail={"student": student.id, "offer": offer.id, "price": str(list_price)},
    )
    return Response(
        {
            "offer_id": offer.id,
            "price": str(list_price),
            "credit": str(credit),
            "due_after_credit": str(due_now),
            "installments": offer.installment_amounts,
            "full_price": str(offer.full_price),
            "student_full_price": str(offer.full_price),
            "subjects": subjects,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_record_payment(request, user_id):
    student = _student(user_id)
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    if not request.data.get("confirmed"):
        return Response({"detail": "أكد أن المبلغ وصل"}, status=400)
    reference = (request.data.get("reference") or "").strip()
    if not reference:
        return Response({"detail": "رقم العملية مطلوب"}, status=400)
    if Payment.objects.filter(gateway_reference=reference, voided_at__isnull=True).exists():
        return Response({"detail": "رقم العملية مسجّل قبل كده"}, status=400)
    method_label = (request.data.get("method") or "transfer").strip()
    pay_kind = (request.data.get("pay_kind") or "installment").strip()
    from billing.settlement import _ensure_rows, _profile

    _ensure_rows(_profile(student))
    quote = quote_for(student)
    offer = (
        DiamondOffer.objects.filter(student=student, status=DiamondOffer.Status.SENT)
        .order_by("-id")
        .first()
    )
    if request.data.get("plan") == "diamond" and offer is None:
        return Response({"detail": "لا توجد خطة مخصصة"}, status=400)
    if offer and request.data.get("plan") == "diamond":
        if pay_kind == "full":
            amount = offer.full_price
            original = offer.list_price
            numbers = []
        else:
            amount = money((offer.installment_amounts or ["0"])[0])
            original = amount
            numbers = [1]
            pay_kind = "installment"
    else:
        option = quote["options"].get("remaining" if pay_kind == "remaining" else pay_kind)
        if pay_kind == "full":
            option = quote["options"]["full"]
        elif pay_kind == "remaining":
            option = quote["options"]["remaining"]
        else:
            option = quote["options"]["installment"]
            pay_kind = "installment"
        if not option or not option.get("available"):
            return Response({"detail": "طريقة الدفع دي مش متاحة للطالب ده"}, status=400)
        amount = money(option["amount"])
        original = money(option.get("list_amount") or amount)
        numbers = option.get("numbers") or []
        offer = None
    payment = settle_confirmed_payment(
        student,
        pay_kind=pay_kind,
        amount=amount,
        original_amount=original,
        installment_numbers=numbers,
        reference=reference,
        method=Payment.Method.MANUAL,
        actor=request.user,
        note=f"{method_label} · {request.data.get('paid_on') or billing_today().isoformat()}",
        diamond_offer=offer if request.data.get("plan") == "diamond" else None,
    )
    AdminAuditLog.objects.create(
        actor=request.user,
        action="record_payment",
        detail={"student": student.id, "payment": payment.id, "reference": reference},
    )
    from billing.plan_engine import access_message
    from billing.trial import billing_payload

    billing = billing_payload(student) or {}
    billing.update(access_message(student))
    return Response(
        {
            "payment_id": payment.id,
            "amount": str(payment.amount),
            "access_message": billing.get("access_message"),
            "billing": billing,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_undo_payment(request, payment_id):
    payment = Payment.objects.filter(id=payment_id).first()
    if not payment:
        return Response({"detail": "الدفعة غير موجودة"}, status=404)
    undo_payment(payment, actor=request.user)
    AdminAuditLog.objects.create(
        actor=request.user,
        action="undo_payment",
        detail={"payment": payment.id},
    )
    return Response({"status": "undone", "payment_id": payment.id})


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_billing_students(request):
    filt = (request.query_params.get("filter") or "").strip()
    rows = []
    students = User.objects.filter(role=User.Role.STUDENT, is_test_student=False).order_by("id")
    for student in students:
        profile = StudentBillingProfile.objects.filter(student=student).first()
        lock = active_lock(student)
        paid = money(0)
        unpaid = []
        paid_count = 0
        total_count = 0
        if profile:
            for row in profile.installments.exclude(status=InstallmentInvoice.Status.VOID):
                total_count += 1
                if row.status == InstallmentInvoice.Status.PAID:
                    paid += money(row.amount)
                    paid_count += 1
                else:
                    unpaid.append(row)
        overdue = any(row.due_date < billing_today() for row in unpaid)
        kind = lock.kind if lock else "gold"
        if filt == "late" and not overdue:
            continue
        if filt == "diamond" and kind != "diamond":
            continue
        if filt == "unpaid" and paid:
            continue
        nxt = unpaid[0] if unpaid else None
        history = [
            {
                "id": sub.id,
                "plan": sub.plan,
                "start_date": sub.start_date.isoformat(),
                "end_date": sub.end_date.isoformat(),
                "active": sub.end_date >= billing_today(),
            }
            for sub in student.subscriptions.order_by("-end_date", "-id")
        ]
        current = next((row for row in history if row["active"]), history[0] if history else None)
        rows.append(
            {
                "id": student.id,
                "full_name": student.full_name,
                "current": current,
                "history": [row for row in history if not current or row["id"] != current["id"]],
                "paid_count": paid_count,
                "total_count": total_count or 3,
                "subscription_line": (
                    f"دافع {paid_count} من {total_count or 3}"
                    + (f" · حتى {nxt.due_date.isoformat()}" if nxt else "")
                ),
                "plan": kind,
                "subjects": list(lock.subjects) if lock else list(ALL_SUBJECTS),
                "paid": str(paid),
                "remaining": str(money(sum((r.amount for r in unpaid), money(0)))),
                "next_due": nxt.due_date.isoformat() if nxt else None,
                "overdue": overdue,
            }
        )
    return Response({"students": rows})


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_postpone(request, user_id):
    student = _student(user_id)
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    profile = StudentBillingProfile.objects.filter(student=student).first()
    if not profile:
        return Response({"detail": "لا توجد أقساط"}, status=400)
    reason = (request.data.get("reason") or "").strip()
    if not reason:
        return Response({"detail": "سبب التأجيل مطلوب"}, status=400)
    try:
        number = int(request.data.get("number"))
    except (TypeError, ValueError):
        return Response({"detail": "رقم القسط غير صحيح"}, status=400)
    row = profile.installments.filter(number=number).exclude(
        status=InstallmentInvoice.Status.VOID
    ).first()
    if not row or row.status == InstallmentInvoice.Status.PAID:
        return Response({"detail": "القسط المدفوع ميعاده ما يتغيرش"}, status=400)
    today = billing_today()
    season = season_end_for(student)
    if request.data.get("restore"):
        lock = active_lock(student)
        plan = lock.version if lock else current_plan()
        later = list(plan.later_due_dates or [])
        new_due = row.due_date if number == 1 else date.fromisoformat(later[number - 2])
    elif request.data.get("due_date"):
        new_due = date.fromisoformat(str(request.data.get("due_date"))[:10])
    else:
        days = int(request.data.get("days") or 0)
        if days not in (7, 14, 30):
            return Response({"detail": "التأجيل أسبوع أو أسبوعين أو 30 يوم"}, status=400)
        new_due = row.due_date + timedelta(days=days)
    if new_due < today:
        return Response({"detail": "الميعاد قبل النهارده"}, status=400)
    prev = profile.installments.filter(number=number - 1).exclude(
        status=InstallmentInvoice.Status.VOID
    ).first()
    if prev and new_due < prev.due_date:
        return Response({"detail": "القسط قبل اللي قبله"}, status=400)
    if new_due > season:
        return Response({"detail": "الميعاد بعد نهاية الاشتراك"}, status=400)
    shift = (new_due - row.due_date).days
    old = row.due_date
    row.due_date = new_due
    row.save(update_fields=["due_date", "updated_at"])
    moved = [{"number": row.number, "from": old.isoformat(), "to": new_due.isoformat()}]
    if request.data.get("shift_later") and shift:
        for later in profile.installments.filter(number__gt=number).exclude(
            status__in=[InstallmentInvoice.Status.PAID, InstallmentInvoice.Status.VOID]
        ):
            before = later.due_date
            later.due_date = before + timedelta(days=shift)
            if later.due_date > season:
                return Response({"detail": "الميعاد بعد نهاية الاشتراك"}, status=400)
            later.save(update_fields=["due_date", "updated_at"])
            moved.append(
                {"number": later.number, "from": before.isoformat(), "to": later.due_date.isoformat()}
            )
    if number == 1:
        profile.installment_1_due = new_due
    elif number == 2:
        profile.installment_2_due = new_due
    elif number == 3:
        profile.installment_3_due = new_due
    profile.save()
    from billing.invoices import refresh_overdue_freezes

    refresh_overdue_freezes(profile_id=profile.id)
    AdminAuditLog.objects.create(
        actor=request.user,
        action="postpone_installment",
        detail={"student": student.id, "reason": reason, "moved": moved},
    )
    return Response({"moved": moved})


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_cancel_diamond(request, user_id):
    return _cancel_diamond(request, user_id, admin=True)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_my_diamond(request):
    if not request.user.is_authenticated:
        return Response({"detail": "سجل الدخول"}, status=401)
    return _cancel_diamond(request, request.user.id, admin=False)


def _cancel_diamond(request, user_id, admin=False):
    student = _student(user_id)
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    offer = (
        DiamondOffer.objects.filter(student=student, status=DiamondOffer.Status.SENT)
        .order_by("-id")
        .first()
    )
    if not offer:
        return Response({"detail": "لا توجد خطة ملغاة قبل الدفع"}, status=400)
    offer.status = DiamondOffer.Status.CANCELLED
    offer.save(update_fields=["status"])
    AdminAuditLog.objects.create(
        actor=request.user,
        action="cancel_diamond",
        detail={"student": student.id, "offer": offer.id},
    )
    return Response({"status": "cancelled"})
