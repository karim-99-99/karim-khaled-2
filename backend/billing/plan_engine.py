"""Versioned payment plans, quotes, and the access text shown to students."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from billing.clock import billing_today
from billing.models import (
    InstallmentInvoice,
    PaymentPlanVersion,
    StudentBillingProfile,
    StudentPlanLock,
)

MONTHS_AR = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)
ORDINALS = ("", "الأول", "الثاني", "الثالث", "الرابع")
ALL_SUBJECTS = ("math", "physics", "chemistry", "biology")
SEASON_CLOSED_TEXT = "انتهى موسم التحصيلي"


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_ar_date(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        value = date.fromisoformat(value[:10])
    return f"{value.day} {MONTHS_AR[value.month - 1]} {value.year}"


def split_amount(total, count: int) -> list[Decimal]:
    """Whole riyals. The first payment takes the remainder."""
    count = max(1, int(count))
    whole = int(money(total))
    base = whole // count
    first = whole - base * (count - 1)
    parts = [money(first)] + [money(base)] * (count - 1)
    # Keep halalas, if any, on the first payment.
    leftover = money(total) - money(whole)
    if leftover:
        parts[0] = money(parts[0] + leftover)
    return parts


def discount_amount(total, percent) -> Decimal:
    total = money(total)
    percent = money(percent)
    saved = (total * percent / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return money(total - saved)


def ensure_default_plan() -> PaymentPlanVersion:
    current = PaymentPlanVersion.objects.order_by("-version").first()
    if current:
        return current
    return PaymentPlanVersion.objects.create(
        version=1,
        installment_count=3,
        later_due_dates=["2027-03-01", "2027-04-01"],
        discount_percent=Decimal("5.00"),
        season_end=date(2027, 6, 15),
        gold_price=Decimal("990.00"),
        biology_price=Decimal("1190.00"),
        four_subject_price=Decimal("3960.00"),
        note="الخطة الأولى",
    )


def current_plan() -> PaymentPlanVersion:
    return ensure_default_plan()


def plan_payload(plan: PaymentPlanVersion | None = None) -> dict:
    plan = plan or current_plan()
    amounts = split_amount(plan.gold_price, plan.installment_count)
    dues = list(plan.later_due_dates or [])
    installments = []
    for index, amount in enumerate(amounts, start=1):
        due = None if index == 1 else (dues[index - 2] if index - 2 < len(dues) else None)
        installments.append(
            {
                "number": index,
                "amount": str(amount),
                "due_date": due,
            }
        )
    full_after = discount_amount(plan.gold_price, plan.discount_percent)
    return {
        "version": plan.version,
        "installment_count": plan.installment_count,
        "discount_percent": str(plan.discount_percent),
        "season_end": plan.season_end.isoformat(),
        "season_end_label": format_ar_date(plan.season_end),
        "gold_price": str(money(plan.gold_price)),
        "gold_full_price": str(full_after),
        "gold_full_saving": str(money(plan.gold_price) - full_after),
        "biology_price": str(money(plan.biology_price)),
        "four_subject_price": str(money(plan.four_subject_price)),
        "installments": installments,
        "later_due_dates": dues,
    }


def diamond_list_price(subject_keys, plan: PaymentPlanVersion | None = None) -> Decimal:
    plan = plan or current_plan()
    keys = [k for k in subject_keys if k in ALL_SUBJECTS]
    if len(keys) >= 4:
        return money(plan.four_subject_price)
    total = Decimal("0.00")
    for key in keys:
        total += money(plan.biology_price if key == "biology" else plan.gold_price)
    return money(total)


def diamond_quote(subject_keys, plan: PaymentPlanVersion | None = None) -> dict:
    plan = plan or current_plan()
    price = diamond_list_price(subject_keys, plan)
    amounts = split_amount(price, plan.installment_count)
    full_after = discount_amount(price, plan.discount_percent)
    return {
        "subjects": list(subject_keys),
        "price": str(price),
        "full_price": str(full_after),
        "installments": [str(a) for a in amounts],
        "installment_count": plan.installment_count,
        "discount_percent": str(plan.discount_percent),
    }


def _profile(user):
    if user is None:
        return None
    return StudentBillingProfile.objects.filter(student_id=user.id).first()


def active_lock(user) -> StudentPlanLock | None:
    if user is None:
        return None
    return (
        StudentPlanLock.objects.filter(student_id=user.id, status=StudentPlanLock.Status.ACTIVE)
        .select_related("version")
        .first()
    )


def season_end_for(user) -> date:
    lock = active_lock(user)
    if lock and lock.season_end:
        return lock.season_end
    return current_plan().season_end


def season_closed(user=None) -> bool:
    return billing_today() > season_end_for(user)


def installment_rows(profile) -> list[InstallmentInvoice]:
    if profile is None:
        return []
    return list(
        profile.installments.exclude(status=InstallmentInvoice.Status.VOID).order_by("number")
    )


def unpaid_rows(profile) -> list[InstallmentInvoice]:
    return [row for row in installment_rows(profile) if row.status != InstallmentInvoice.Status.PAID]


def paid_rows(profile) -> list[InstallmentInvoice]:
    return [row for row in installment_rows(profile) if row.status == InstallmentInvoice.Status.PAID]


def any_installment_paid(profile) -> bool:
    if profile is None:
        return False
    if profile.installment_1_paid_at or profile.installment_2_paid_at or profile.installment_3_paid_at:
        return True
    return bool(paid_rows(profile))


def access_until_for(user) -> date | None:
    profile = _profile(user)
    if profile is None:
        return None
    unpaid = unpaid_rows(profile)
    if any_installment_paid(profile) and not unpaid:
        return season_end_for(user)
    if unpaid and any_installment_paid(profile):
        return unpaid[0].due_date
    return None


def days_until(target: date | None) -> int | None:
    if target is None:
        return None
    return max((target - billing_today()).days, 0)


def _next_unpaid_overdue(profile) -> InstallmentInvoice | None:
    today = billing_today()
    for row in unpaid_rows(profile):
        if row.due_date < today:
            return row
    return None


def access_message(user) -> dict:
    """Student-facing subscription status. Dates come from saved installments."""
    profile = _profile(user)
    today = billing_today()
    season_end = season_end_for(user)
    closed = today > season_end
    base = {
        "access_until": None,
        "days_remaining": None,
        "access_message": "",
        "season_closed": closed,
        "season_end": season_end.isoformat(),
    }
    if closed:
        base["access_message"] = SEASON_CLOSED_TEXT
        return base
    if profile is None:
        return base

    now = timezone.now()
    trial_active = bool(
        profile.trial_started_at
        and profile.trial_ends_at
        and profile.trial_started_at <= now < profile.trial_ends_at
        and not any_installment_paid(profile)
    )
    if trial_active:
        end_day = timezone.localtime(profile.trial_ends_at).date()
        base["access_until"] = end_day.isoformat()
        base["access_message"] = f"أسبوعك المجاني شغّال حتى {format_ar_date(end_day)}"
        return base

    if not any_installment_paid(profile):
        if profile.trial_ends_at and now >= profile.trial_ends_at:
            base["access_message"] = "انتهى الأسبوع المجاني. صفحة الدفع ما زالت متاحة."
        return base

    overdue = _next_unpaid_overdue(profile)
    if overdue:
        base["access_until"] = overdue.due_date.isoformat()
        label = ORDINALS[overdue.number] if overdue.number < len(ORDINALS) else str(overdue.number)
        base["access_message"] = (
            f"القسط {label} كان مستحق {format_ar_date(overdue.due_date)}. "
            "ادفعه عشان تنفتح لك الدروس الجديدة"
        )
        return base

    unpaid = unpaid_rows(profile)
    if not unpaid:
        base["access_until"] = season_end.isoformat()
        base["access_message"] = (
            "اشتراكك ساري إلى نهاية اختبار التحصيلي، الفترة الثانية · "
            f"حتى {format_ar_date(season_end)}"
        )
        return base

    nxt = unpaid[0]
    remaining = days_until(nxt.due_date)
    label = ORDINALS[nxt.number] if nxt.number < len(ORDINALS) else str(nxt.number)
    base["access_until"] = nxt.due_date.isoformat()
    base["days_remaining"] = remaining
    base["access_message"] = (
        f"المتبقي في اشتراكك {remaining} يوم · مفعّل حتى {format_ar_date(nxt.due_date)}. "
        f"القسط {label} {int(money(nxt.amount)) if money(nxt.amount) == money(nxt.amount).to_integral_value() else money(nxt.amount)} ريال في نفس الموعد"
    )
    return base


def bundled_due_now(profile) -> list[InstallmentInvoice]:
    """Unpaid installments whose due date has arrived, at least the next one."""
    unpaid = unpaid_rows(profile)
    if not unpaid:
        return []
    today = billing_today()
    due = [row for row in unpaid if row.due_date <= today]
    if not due:
        return [unpaid[0]]
    # Include the next future installment only when every unpaid due has passed?
    # No: payments whose dates have passed join the first payment.
    return due


def quote_for(user) -> dict:
    plan = current_plan()
    lock = active_lock(user)
    profile = _profile(user)
    percent = lock.discount_percent if lock else plan.discount_percent
    list_price = money(lock.list_price) if lock else money(plan.gold_price)
    paid = any_installment_paid(profile)
    unpaid = unpaid_rows(profile)
    today = billing_today()
    closed = today > season_end_for(user)

    full_price = discount_amount(list_price, percent)
    remaining_list = money(sum((row.amount for row in unpaid), Decimal("0")))
    next_overdue = bool(unpaid and unpaid[0].due_date < today)
    remaining_discount = (
        paid and len(unpaid) >= 2 and not next_overdue and not closed
    )
    remaining_price = (
        discount_amount(remaining_list, percent) if remaining_discount else remaining_list
    )

    due_now = bundled_due_now(profile) if profile else []
    due_now_amount = money(sum((row.amount for row in due_now), Decimal("0")))
    all_dues_passed = bool(unpaid) and all(row.due_date <= today for row in unpaid)
    first_payment_full_only = (not paid) and all_dues_passed and len(unpaid) > 0

    options = {
        "full": {
            "available": (not paid) and not closed,
            "list_amount": str(list_price),
            "amount": str(full_price),
            "saving": str(money(list_price) - full_price),
        },
        "installment": {
            "available": (not closed)
            and bool(due_now)
            and not first_payment_full_only
            and not (paid and remaining_discount and False),
            "amount": str(due_now_amount if due_now else "0.00"),
            "numbers": [row.number for row in due_now],
        },
        "remaining": {
            "available": remaining_discount and not closed,
            "list_amount": str(remaining_list),
            "amount": str(remaining_price),
            "saving": str(money(remaining_list) - remaining_price) if remaining_discount else "0.00",
        },
    }
    if first_payment_full_only:
        options["installment"]["available"] = False
        options["full"]["available"] = True
    if paid:
        options["full"]["available"] = False
        # One leftover installment is paid at its own amount, with no discount.
        if len(unpaid) == 1 or next_overdue:
            options["installment"]["available"] = bool(unpaid) and not closed
            options["remaining"]["available"] = False

    return {
        "plan_version": lock.version.version if lock else plan.version,
        "kind": lock.kind if lock else "gold",
        "subjects": list(lock.subjects) if lock else list(ALL_SUBJECTS),
        "discount_percent": str(percent),
        "list_price": str(list_price),
        "options": options,
        "season_closed": closed,
    }


def schedule_for_new_student(plan: PaymentPlanVersion, first_due: date, list_price=None) -> list[dict]:
    price = money(list_price if list_price is not None else plan.gold_price)
    amounts = split_amount(price, plan.installment_count)
    later = [date.fromisoformat(str(d)[:10]) for d in (plan.later_due_dates or [])]
    rows = []
    for index, amount in enumerate(amounts, start=1):
        due = first_due if index == 1 else later[index - 2]
        rows.append({"number": index, "amount": amount, "due_date": due})
    return rows


@transaction.atomic
def sync_unlocked_installments(profile: StudentBillingProfile) -> None:
    """Students who have not paid yet follow the current plan."""
    if profile is None or any_installment_paid(profile):
        return
    if active_lock(profile.student):
        return
    plan = current_plan()
    first_due = profile.installment_1_due or billing_today()
    expected = schedule_for_new_student(plan, first_due)
    current = {
        row.number: row
        for row in profile.installments.exclude(status=InstallmentInvoice.Status.VOID)
    }
    if len(current) == len(expected) and all(
        current.get(item["number"])
        and current[item["number"]].amount == item["amount"]
        and current[item["number"]].due_date == item["due_date"]
        for item in expected
    ):
        return
    first_due = profile.installment_1_due or billing_today()
    schedule = schedule_for_new_student(plan, first_due)
    keep = {row["number"] for row in schedule}
    for row in profile.installments.all():
        if row.number not in keep and row.status != InstallmentInvoice.Status.PAID:
            row.status = InstallmentInvoice.Status.VOID
            row.save(update_fields=["status", "updated_at"])
    for item in schedule:
        row, _ = InstallmentInvoice.objects.get_or_create(
            profile=profile,
            number=item["number"],
            defaults={
                "amount": item["amount"],
                "due_date": item["due_date"],
                "status": InstallmentInvoice.Status.SCHEDULED,
            },
        )
        if row.status == InstallmentInvoice.Status.PAID:
            continue
        row.amount = item["amount"]
        row.due_date = item["due_date"]
        if row.status == InstallmentInvoice.Status.VOID:
            row.status = InstallmentInvoice.Status.SCHEDULED
        row.save()
    if schedule:
        profile.installment_1_due = schedule[0]["due_date"]
        profile.installment_2_due = schedule[1]["due_date"] if len(schedule) > 1 else None
        profile.installment_3_due = schedule[2]["due_date"] if len(schedule) > 2 else None
        profile.save(
            update_fields=[
                "installment_1_due",
                "installment_2_due",
                "installment_3_due",
                "updated_at",
            ]
        )


@transaction.atomic
def lock_student_plan(user, *, kind="gold", subjects=None, list_price=None, version=None):
    existing = active_lock(user)
    if existing:
        return existing
    plan = version or current_plan()
    subjects = list(subjects or ALL_SUBJECTS)
    price = money(list_price if list_price is not None else plan.gold_price)
    season = plan.season_end
    # A later season end promised to everyone also applies to this student.
    latest = current_plan()
    if latest.season_end > season:
        season = latest.season_end
    return StudentPlanLock.objects.create(
        student=user,
        version=plan,
        kind=kind,
        subjects=subjects,
        list_price=price,
        discount_percent=plan.discount_percent,
        season_end=season,
        status=StudentPlanLock.Status.ACTIVE,
    )


@transaction.atomic
def save_new_plan(*, installment_count, later_due_dates, discount_percent, season_end, gold_price, biology_price, four_subject_price, actor=None, note="") -> PaymentPlanVersion:
    previous = current_plan()
    count = int(installment_count)
    if count < 1 or count > 4:
        raise ValueError("عدد الدفعات من 1 إلى 4")
    dues = [str(d)[:10] for d in later_due_dates]
    if len(dues) != count - 1:
        raise ValueError("مواعيد الدفعات التالية لازم تساوي عدد الدفعات ناقص واحد")
    parsed = [date.fromisoformat(d) for d in dues]
    if parsed != sorted(parsed):
        raise ValueError("مواعيد الأقساط لازم تكون بالترتيب")
    season = date.fromisoformat(str(season_end)[:10])
    if parsed and parsed[-1] > season:
        raise ValueError("آخر قسط بعد نهاية الاشتراك")
    plan = PaymentPlanVersion.objects.create(
        version=previous.version + 1,
        installment_count=count,
        later_due_dates=dues,
        discount_percent=money(discount_percent),
        season_end=season,
        gold_price=money(gold_price),
        biology_price=money(biology_price),
        four_subject_price=money(four_subject_price),
        created_by=actor,
        note=note or "",
    )
    # A later exam date is promised to everyone. An earlier one stays on old locks.
    if season > previous.season_end:
        StudentPlanLock.objects.filter(status=StudentPlanLock.Status.ACTIVE).update(
            season_end=season
        )
        from billing.models import Subscription

        Subscription.objects.filter(end_date__gte=billing_today(), end_date__lt=season).update(
            end_date=season
        )
    # Unpaid students pick up the new plan the next time their quote is read.
    for profile in StudentBillingProfile.objects.all():
        sync_unlocked_installments(profile)
    return plan


def preview_plan(data: dict) -> dict:
    count = int(data.get("installment_count") or 3)
    price = money(data.get("gold_price") or current_plan().gold_price)
    percent = money(data.get("discount_percent") or current_plan().discount_percent)
    amounts = split_amount(price, count)
    return {
        "installments": [str(a) for a in amounts],
        "full_price": str(discount_amount(price, percent)),
        "saving": str(money(price) - discount_amount(price, percent)),
    }
