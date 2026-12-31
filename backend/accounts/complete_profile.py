"""Mandatory profile completion after Telegram signup."""

from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .phone import normalize_phone, phones_match_query, to_e164
from .serializers import UserSerializer


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def complete_profile(request):
    user = request.user
    if not getattr(user, "is_student", False):
        return Response({"detail": "إكمال البيانات للطلبة فقط"}, status=status.HTTP_403_FORBIDDEN)

    first = str(request.data.get("first_name") or "").strip()
    middle = str(request.data.get("middle_name") or "").strip()
    last = str(request.data.get("last_name") or "").strip()
    phone = str(request.data.get("phone") or "").strip()
    region = str(request.data.get("region") or "").strip()
    city = str(request.data.get("city") or "").strip()
    school_name = str(request.data.get("school_name") or "").strip()
    school_type = str(request.data.get("school_type") or "").strip()
    gender = str(request.data.get("gender") or "").strip()
    guardian = str(request.data.get("guardian_phone") or "").strip()
    agreed = request.data.get("terms_accepted") in (True, "true", "1", 1)

    errors = {}
    if not first:
        errors["first_name"] = "الاسم الأول مطلوب"
    if not middle:
        errors["middle_name"] = "الاسم الأوسط مطلوب"
    if not last:
        errors["last_name"] = "اسم العائلة مطلوب"
    if not phone:
        errors["phone"] = "رقم الجوال مطلوب"
    if not region:
        errors["region"] = "المنطقة مطلوبة"
    if not city:
        errors["city"] = "المدينة مطلوبة"
    if not school_name:
        errors["school_name"] = "اسم المدرسة مطلوب"
    if school_type not in {"government", "private"}:
        errors["school_type"] = "اختر نوع المدرسة"
    if gender not in {"male", "female"}:
        errors["gender"] = "اختر الجنس"
    if not agreed:
        errors["terms_accepted"] = "يلزم الموافقة على الشروط"
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)

    normalized = normalize_phone(phone)
    if len(normalized) < 10:
        return Response({"phone": "رقم الجوال غير صحيح"}, status=status.HTTP_400_BAD_REQUEST)
    for candidate in phones_match_query(phone):
        if user.__class__.objects.filter(phone=candidate).exclude(pk=user.pk).exists():
            return Response({"phone": "رقم الجوال مسجل بالفعل"}, status=status.HTTP_400_BAD_REQUEST)

    guardian_value = ""
    if guardian:
        guardian_norm = normalize_phone(guardian)
        if len(guardian_norm) < 10:
            return Response(
                {"guardian_phone": "رقم جوال ولي الأمر غير صحيح"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        guardian_value = to_e164(guardian) or guardian_norm

    user.full_name = f"{first} {middle} {last}".strip()
    user.phone = to_e164(phone) or normalized
    user.region = region
    user.city = city
    user.school_name = school_name
    user.school_type = school_type
    user.gender = gender
    user.guardian_phone = guardian_value
    user.terms_accepted_at = timezone.now()
    user.save(
        update_fields=[
            "full_name",
            "phone",
            "region",
            "city",
            "school_name",
            "school_type",
            "gender",
            "guardian_phone",
            "terms_accepted_at",
        ]
    )
    return Response(UserSerializer(user).data)
