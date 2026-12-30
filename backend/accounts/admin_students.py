"""Admin student list, file, phone check, group move, and guarded delete."""

import re

from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from billing.models import Payment
from billing.trial import billing_payload
from core.permissions import IsAdmin
from groups.models import GroupStudent, StudyGroup

from .models import User
from .phone import normalize_phone, to_e164


def _fold(value):
    text = str(value or "")
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي")):
        text = text.replace(src, dst)
    return text.strip().lower()


def _words(name):
    return [part for part in str(name or "").split() if part]


def _subscription_line(user, billing):
    rows = [row for row in ((billing or {}).get("installments") or []) if row.get("status") != "void"]
    if not rows:
        return ""
    paid = sum(1 for row in rows if row.get("status") == "paid")
    nxt = next((row for row in rows if row.get("status") != "paid"), None)
    line = f"دافع {paid} من {len(rows)}"
    if nxt and nxt.get("due_date"):
        line += f" · حتى {nxt['due_date']}"
    return line


def _status(user, billing):
    if not user.is_active:
        return "off", "موقوف"
    installments = (billing or {}).get("installments") or []
    if any(row.get("overdue") and row.get("status") in ("open", "scheduled") for row in installments):
        return "late", "قسط متأخر"
    if (billing or {}).get("installment_1_paid") or (billing or {}).get("installment_2_paid"):
        return "sub", "مشترك"
    if (billing or {}).get("trial_active"):
        return "try", "في المجاني"
    if (billing or {}).get("trial_ended"):
        return "end", "انتهى المجاني"
    return "new", "لم يبدأ"


def _row(user):
    membership = user.group_memberships.select_related("group").first()
    billing = billing_payload(user) or {}
    key, label = _status(user, billing)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "phone": user.phone or "",
        "school_name": user.school_name or "",
        "city": user.city or "",
        "region": user.region or "",
        "group_id": membership.group_id if membership else None,
        "group_name": membership.group.name if membership else "",
        "status": key,
        "status_label": label,
        "subscription_line": _subscription_line(user, billing),
        "guardian_missing": not bool((user.guardian_phone or "").strip()),
        "name_incomplete": len(_words(user.full_name)) < 3,
        "is_active": user.is_active,
    }


def _students():
    return (
        User.objects.filter(role=User.Role.STUDENT, is_test_student=False)
        .prefetch_related("group_memberships__group")
        .order_by("full_name", "id")
    )


def _matches(row, query):
    if not query:
        return True
    folded = _fold(query)
    digits = re.sub(r"\D", "", query)
    hay = " ".join([_fold(row["full_name"]), _fold(row["school_name"]), _fold(row["phone"])])
    if folded and folded in hay:
        return True
    if digits and digits in re.sub(r"\D", "", row["phone"] or ""):
        return True
    return False


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_student_list(request):
    query = (request.query_params.get("q") or "").strip()
    chosen = (request.query_params.get("filter") or "all").strip()
    try:
        page = max(1, int(request.query_params.get("page") or 1))
    except ValueError:
        page = 1
    rows = [_row(user) for user in _students()]
    searched = [row for row in rows if _matches(row, query)]

    def keep(row, key):
        if key == "all":
            return True
        if key == "ng":
            return not row["group_id"]
        if key == "nm":
            return row["name_incomplete"]
        return row["status"] == key

    counts = {
        key: sum(1 for row in searched if keep(row, key))
        for key in ("all", "ng", "late", "end", "try", "sub", "new", "off", "nm")
    }
    filtered = [row for row in searched if keep(row, chosen)]
    size = 20
    start = (page - 1) * size
    return Response(
        {
            "count": len(filtered),
            "page": page,
            "page_size": size,
            "counts": counts,
            "results": filtered[start : start + size],
        }
    )


@api_view(["GET", "PATCH"])
@permission_classes([IsAdmin])
def admin_student_detail(request, user_id):
    user = User.objects.filter(id=user_id, role=User.Role.STUDENT, is_test_student=False).first()
    if not user:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    if request.method == "PATCH":
        if "phone" in request.data:
            raw = str(request.data.get("phone") or "")
            digits = re.sub(r"\D", "", raw)
            if len(digits) != 10:
                return Response({"detail": "الجوال 10 أرقام"}, status=400)
            local = normalize_phone(raw) or digits
            stored = to_e164(local) or local
            clash = (
                User.objects.filter(Q(phone=stored) | Q(phone=local) | Q(phone=digits))
                .exclude(id=user.id)
                .exists()
            )
            if clash:
                return Response({"detail": "الجوال مستخدم لطالب آخر"}, status=400)
            user.phone = stored
        for field in ("full_name", "school_name", "region", "city", "guardian_phone"):
            if field in request.data:
                setattr(user, field, str(request.data.get(field) or "").strip())
        user.save()
    billing = billing_payload(user) or {}
    payments = list(
        Payment.objects.filter(student=user).order_by("-id").values(
            "id", "amount", "method", "status", "created_at"
        )[:20]
    )
    membership = GroupStudent.objects.filter(student=user).select_related("group").first()
    return Response(
        {
            **_row(user),
            "email": user.email,
            "gender": user.gender or "",
            "guardian_phone": user.guardian_phone or "",
            "school_type": user.school_type or "",
            "created_at": user.created_at,
            "billing": billing,
            "payments": payments,
            "group_id": membership.group_id if membership else None,
            "group_name": membership.group.name if membership else "",
            "has_paid_payment": Payment.objects.filter(
                student=user, status=Payment.Status.SUCCESS
            ).exists(),
        }
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_student_assign(request):
    group = StudyGroup.objects.filter(id=request.data.get("group_id")).first()
    if not group:
        return Response({"detail": "اختر المجموعة"}, status=400)
    ids = request.data.get("student_ids") or []
    if request.data.get("student_id"):
        ids = [request.data.get("student_id")]
    from groups.capacity import GROUP_CAPACITY, capacity_error

    incoming = []
    for raw in ids:
        student = User.objects.filter(id=raw, role=User.Role.STUDENT).first()
        if student:
            incoming.append(student)
    already = GroupStudent.objects.filter(group=group, student__in=incoming).count()
    if group.student_links.count() - already + len(incoming) > GROUP_CAPACITY:
        return Response({"detail": capacity_error()}, status=400)
    moved = []
    for student in incoming:
        GroupStudent.objects.filter(student=student).exclude(group=group).delete()
        GroupStudent.objects.get_or_create(group=group, student=student)
        moved.append(student.id)
    return Response({"moved": moved, "group_id": group.id, "detail": "تم نقل الطلاب"})


def student_delete_blocked(user, confirm_name):
    if user.role != User.Role.STUDENT:
        return None
    if Payment.objects.filter(student=user, status=Payment.Status.SUCCESS).exists():
        return "هذا الطالب له دفعة وصلت، فلا يمكن حذفه. استخدم الإيقاف."
    if str(confirm_name or "").strip() != (user.full_name or "").strip():
        return "اكتب اسم الطالب للتأكيد."
    return None
