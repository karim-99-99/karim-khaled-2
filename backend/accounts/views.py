from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from core.access import assign_teacher_subject_role, subjects_missing_main_teacher
from core.permissions import IsAdmin
from groups.models import GroupStudent, GroupTeacher, TeacherSubjectRole
from groups.serializers import AdminUserSerializer, _subscription_info
from .models import User
from .serializers import (
    ChangePasswordSerializer,
    EmailTokenObtainPairSerializer,
    EpochTokenRefreshSerializer,
    RegisterSerializer,
    UserSerializer,
)


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer
    permission_classes = [permissions.AllowAny]


class RefreshView(TokenRefreshView):
    serializer_class = EpochTokenRefreshSerializer
    permission_classes = [permissions.AllowAny]


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return (
            User.objects.select_related("taught_subject")
            .filter(pk=self.request.user.pk)
            .first()
            or self.request.user
        )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def change_password(request):
    """Change password: requires current password, then new password + confirm."""
    token = getattr(request, "auth", None)
    if token is not None and token.get("via_admin"):
        return Response({"detail": "تغيير كلمة المرور مقفول من جلسة المدير"}, status=403)
    serializer = ChangePasswordSerializer(
        data=request.data, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    request.user.set_password(serializer.validated_data["new_password"])
    request.user.save(update_fields=["password"])
    return Response({"detail": "تم تغيير كلمة المرور بنجاح"})


@api_view(["GET"])
@permission_classes([IsAdmin])
def available_students(request):
    """Students who are NOT yet a member of ANY group (for the add-student picker)."""
    from groups.prefetch import active_subs_prefetch

    in_group_ids = GroupStudent.objects.values_list("student_id", flat=True)
    qs = (
        User.objects.filter(role=User.Role.STUDENT)
        .exclude(id__in=in_group_ids)
        .prefetch_related(active_subs_prefetch())
    )
    search = request.query_params.get("search")
    if search:
        qs = qs.filter(full_name__icontains=search) | qs.filter(phone__icontains=search)
    return Response(AdminUserSerializer(qs.order_by("full_name"), many=True).data)


@api_view(["GET"])
@permission_classes([IsAdmin])
def teacher_list(request):
    """All teachers (a teacher can be assigned to several groups/subjects)."""
    from groups.prefetch import active_subs_prefetch

    qs = (
        User.objects.filter(role=User.Role.TEACHER)
        .select_related("taught_subject")
        .prefetch_related("subject_roles", active_subs_prefetch())
        .order_by("full_name")
    )
    return Response(AdminUserSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_accounts(request):
    """
    Directory of all accounts. Prefetched in bulk (no per-user N+1 queries).
    """
    from django.db.models import Prefetch
    from django.utils import timezone

    from billing.models import Subscription

    today = timezone.now().date()
    active_subs = Prefetch(
        "subscriptions",
        queryset=Subscription.objects.filter(end_date__gte=today).order_by("-end_date"),
        to_attr="_active_subs",
    )

    from accounts.models import ParentTelegramLink
    from accounts.parent_telegram import ensure_parent_link_code, parent_link_url
    from billing.trial import billing_payload

    _fill_missing_parent_codes()

    students = []
    for u in (
        User.objects.filter(role=User.Role.STUDENT, is_test_student=False)
        .select_related("billing_profile")
        .prefetch_related(
            Prefetch(
                "group_memberships",
                queryset=GroupStudent.objects.select_related("group"),
            ),
            Prefetch(
                "parent_telegram_links",
                queryset=ParentTelegramLink.objects.filter(is_active=True),
                to_attr="_active_parent_links",
            ),
            active_subs,
        )
        .order_by("-created_at")
    ):
        groups = [m.group.name for m in u.group_memberships.all()]
        parent_links = getattr(u, "_active_parent_links", None)
        if parent_links is None:
            parent_links = list(
                ParentTelegramLink.objects.filter(student=u, is_active=True)
            )
        sub_payload = _subscription_payload(u)
        students.append(
            {
                "id": u.id,
                "full_name": u.full_name,
                "phone": u.phone,
                "email": u.email,
                "gender": u.gender,
                "role": u.role,
                "region": u.region or "",
                "city": u.city or "",
                "school_name": u.school_name or "",
                "school_type": u.school_type or "",
                "guardian_phone": u.guardian_phone or "",
                "is_active": u.is_active,
                "has_usable_password": u.has_usable_password(),
                "created_at": u.created_at,
                "subscription": sub_payload,
                "billing": billing_payload(u),
                "groups": groups,
                "groups_count": len(groups),
                "parent_telegram": {
                    "code": ensure_parent_link_code(u),
                    "url": parent_link_url(u),
                    "linked": len(parent_links) > 0,
                    "linked_count": len(parent_links),
                },
            }
        )

    teachers = []
    for u in (
        User.objects.filter(role=User.Role.TEACHER)
        .select_related("taught_subject")
        .prefetch_related(
            Prefetch(
                "teaching_assignments",
                queryset=GroupTeacher.objects.select_related("group", "subject"),
            ),
            Prefetch(
                "subject_roles",
                queryset=TeacherSubjectRole.objects.select_related("subject"),
            ),
        )
        .order_by("-created_at")
    ):
        links = list(u.teaching_assignments.all())
        roles = list(u.subject_roles.all())
        group_names = sorted({link.group.name for link in links})
        main_role = next((r for r in roles if r.role == TeacherSubjectRole.Role.MAIN), None)
        subject_id = None
        subject_name = None
        subject_role = TeacherSubjectRole.Role.SECONDARY
        if main_role:
            subject_id = main_role.subject_id
            subject_name = main_role.subject.name
            subject_role = TeacherSubjectRole.Role.MAIN
        elif u.taught_subject_id:
            subject_id = u.taught_subject_id
            subject_name = u.taught_subject.name
            subject_role = TeacherSubjectRole.Role.MAIN
        elif roles:
            subject_id = roles[0].subject_id
            subject_name = roles[0].subject.name
            subject_role = roles[0].role
        elif links:
            subject_id = links[0].subject_id
            subject_name = links[0].subject.name
            subject_role = TeacherSubjectRole.Role.SECONDARY
        teachers.append(
            {
                "id": u.id,
                "full_name": u.full_name,
                "phone": u.phone,
                "email": u.email,
                "role": u.role,
                "is_active": u.is_active,
                "has_usable_password": u.has_usable_password(),
                "created_at": u.created_at,
                "subject_id": subject_id,
                "subject_name": subject_name,
                "subject_role": subject_role,
                "subject_roles": [
                    {
                        "subject_id": r.subject_id,
                        "subject_name": r.subject.name,
                        "role": r.role,
                    }
                    for r in roles
                ],
                "groups": group_names,
                "groups_count": len(group_names),
            }
        )

    from core.plans import GOLD_PLANS

    gold_without_group = [
        {
            "id": s["id"],
            "full_name": s["full_name"],
            "email": s["email"],
            "phone": s["phone"],
            "subscription_plan": (s.get("subscription") or {}).get(
                "subscription_plan"
            ),
            "subscription_end": (s.get("subscription") or {}).get(
                "subscription_end"
            ),
        }
        for s in students
        if (s.get("groups_count") or 0) == 0
        and (s.get("subscription") or {}).get("subscription_status") == "active"
        and (s.get("subscription") or {}).get("subscription_plan") in GOLD_PLANS
    ]

    return Response(
        {
            "students": students,
            "teachers": teachers,
            "totals": {"students": len(students), "teachers": len(teachers)},
            "subjects_missing_main": subjects_missing_main_teacher(),
            "gold_without_group": gold_without_group,
        }
    )


def _fill_missing_parent_codes():
    """One update for every student missing a parent code, not a save per row."""
    import secrets

    from django.db.models import Q

    missing = list(
        User.objects.filter(role=User.Role.STUDENT)
        .filter(Q(parent_link_code__isnull=True) | Q(parent_link_code=""))
        .only("id", "parent_link_code")
    )
    if not missing:
        return
    used = set(
        User.objects.exclude(Q(parent_link_code__isnull=True) | Q(parent_link_code=""))
        .values_list("parent_link_code", flat=True)
    )
    for student in missing:
        code = secrets.token_urlsafe(9)[:12]
        while code in used:
            code = secrets.token_urlsafe(9)[:12]
        student.parent_link_code = code
        used.add(code)
    User.objects.bulk_update(missing, ["parent_link_code"])


def _subscription_payload(user):
    """Use prefetched `_active_subs` when present to avoid extra DB hits."""
    cached = getattr(user, "_active_subs", None)
    if cached is not None:
        if not cached:
            return {
                "subscription_status": "expired",
                "subscription_plan": None,
                "subscription_plan_label": None,
                "subscription_start": None,
                "subscription_end": None,
                "subscription_days_remaining": 0,
            }
        sub = cached[0]
        return {
            "subscription_status": "active",
            "subscription_plan": sub.plan,
            "subscription_plan_label": sub.get_plan_display(),
            "subscription_start": sub.start_date,
            "subscription_end": sub.end_date,
            "subscription_days_remaining": sub.days_remaining,
        }
    return _subscription_info(user)


@api_view(["PATCH", "POST"])
@permission_classes([IsAdmin])
def set_user_active(request, user_id):
    """Admin activates/deactivates an account. Inactive accounts cannot log in."""
    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"detail": "المستخدم غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if user.is_admin_role:
        return Response(
            {"detail": "لا يمكن تعطيل حساب مدير"}, status=status.HTTP_400_BAD_REQUEST
        )
    raw = request.data.get("is_active", not user.is_active)
    if isinstance(raw, str):
        want_active = raw.strip().lower() in ("1", "true", "yes", "on")
    else:
        want_active = bool(raw)
    # Medium #21: deactivating is platform-wide — require explicit confirm flag.
    if user.is_active and not want_active:
        confirmed = request.data.get("confirm_platform_deactivate")
        if confirmed in (True, "true", "1", 1, "yes"):
            pass
        else:
            return Response(
                {
                    "detail": (
                        "إيقاف الحساب يعطّل دخوله للمنصة كلها (وليس المجموعة فقط). "
                        "أعد الطلب مع confirm_platform_deactivate=true بعد التأكيد."
                    ),
                    "requires_confirm": True,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
    user.is_active = want_active
    user.save(update_fields=["is_active"])
    return Response(AdminUserSerializer(user).data)


@api_view(["PATCH", "POST"])
@permission_classes([IsAdmin])
def set_user_role(request, user_id):
    """Admin sets whether an account is a student or teacher (+ teacher subject)."""
    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"detail": "المستخدم غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if user.is_admin_role:
        return Response(
            {"detail": "لا يمكن تعديل دور المدير"}, status=status.HTTP_400_BAD_REQUEST
        )
    role = request.data.get("role")
    if role not in (User.Role.STUDENT, User.Role.TEACHER):
        return Response({"detail": "دور غير صحيح"}, status=status.HTTP_400_BAD_REQUEST)
    user.role = role
    if role == User.Role.TEACHER:
        subject_id = request.data.get("taught_subject")
        subject_role = request.data.get("subject_role") or TeacherSubjectRole.Role.MAIN
        if subject_id:
            from catalog.models import Subject

            subject = Subject.objects.filter(id=subject_id).first()
            if not subject:
                return Response(
                    {"detail": "المادة غير موجودة"}, status=status.HTTP_404_NOT_FOUND
                )
            user.save()
            assign_teacher_subject_role(user, subject, subject_role)
            user.refresh_from_db()
            return Response(AdminUserSerializer(user).data)
    else:
        user.taught_subject = None
        TeacherSubjectRole.objects.filter(teacher=user).delete()
    user.save()
    return Response(AdminUserSerializer(user).data)


@api_view(["PATCH", "POST"])
@permission_classes([IsAdmin])
def set_teacher_subject(request, user_id):
    """Admin sets a teacher's subject + main/secondary role (default: main)."""
    from catalog.models import Subject

    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"detail": "المستخدم غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if user.role != User.Role.TEACHER:
        return Response(
            {"detail": "هذا الحساب ليس مدرساً"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    subject_id = request.data.get("taught_subject")
    if not subject_id:
        return Response(
            {"detail": "المادة مطلوبة"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    subject = Subject.objects.filter(id=subject_id).first()
    if not subject:
        return Response({"detail": "المادة غير موجودة"}, status=status.HTTP_404_NOT_FOUND)

    subject_role = request.data.get("subject_role") or request.data.get("role")
    if subject_role not in (
        TeacherSubjectRole.Role.MAIN,
        TeacherSubjectRole.Role.SECONDARY,
    ):
        # Legacy admin UI only sent taught_subject → treat as main for that subject.
        subject_role = TeacherSubjectRole.Role.MAIN

    assign_teacher_subject_role(user, subject, subject_role)
    user.refresh_from_db()

    # Keep group assignments aligned when promoting/switching main subject.
    if subject_role == TeacherSubjectRole.Role.MAIN:
        for link in GroupTeacher.objects.filter(teacher=user).select_related("group"):
            conflict = (
                GroupTeacher.objects.filter(
                    group=link.group, teacher=user, subject=subject
                )
                .exclude(pk=link.pk)
                .exists()
            )
            if conflict:
                link.delete()
            elif link.subject_id != subject.id:
                link.subject = subject
                link.save(update_fields=["subject"])

    return Response(
        {
            **AdminUserSerializer(user).data,
            "taught_subject": user.taught_subject_id,
            "taught_subject_name": subject.name if user.taught_subject_id == subject.id else (
                user.taught_subject.name if user.taught_subject_id else None
            ),
            "subject_id": subject.id,
            "subject_name": subject.name,
            "subject_role": subject_role,
            "subjects_missing_main": subjects_missing_main_teacher(),
        }
    )


@api_view(["PATCH", "POST"])
@permission_classes([IsAdmin])
def set_user_password(request, user_id):
    """
    Admin sets a new password for a user.
    Plaintext passwords are never stored or returned — only a new hash is saved.
    """
    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"detail": "المستخدم غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if user.is_admin_role and user.id != request.user.id:
        return Response(
            {"detail": "لا يمكن تغيير كلمة مرور مدير آخر"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    password = (request.data.get("password") or "").strip()
    if len(password) < 8:
        return Response(
            {"detail": "كلمة المرور يجب أن تكون 8 أحرف على الأقل"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user.set_password(password)
    user.save(update_fields=["password"])
    return Response(
        {
            "id": user.id,
            "full_name": user.full_name,
            "has_usable_password": True,
            "detail": "تم تعيين كلمة المرور بنجاح",
        }
    )


@api_view(["DELETE", "POST"])
@permission_classes([IsAdmin])
def delete_user(request, user_id):
    """Admin permanently deletes a student or teacher account."""
    from core.models import AdminAuditLog

    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"detail": "المستخدم غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if user.id == request.user.id:
        return Response(
            {"detail": "لا يمكنك حذف حسابك أنت"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if user.is_admin_role:
        return Response(
            {"detail": "لا يمكن حذف حساب مدير"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if user.role == User.Role.STUDENT:
        from .admin_students import student_delete_blocked

        blocked = student_delete_blocked(
            user, request.data.get("confirm_name") or request.query_params.get("confirm_name")
        )
        if blocked:
            return Response({"detail": blocked}, status=status.HTTP_400_BAD_REQUEST)

    detail = {
        "deleted_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
    }
    # Clear group links first for a clean delete.
    GroupStudent.objects.filter(student=user).delete()
    GroupTeacher.objects.filter(teacher=user).delete()
    user.delete()
    AdminAuditLog.objects.create(
        actor=request.user,
        action="delete_user",
        detail=detail,
    )
    return Response({"status": "deleted", **detail})

