from rest_framework import serializers

from accounts.models import User
from .models import GroupStudent, GroupTeacher, StudyGroup


def _had_any_subscription(user) -> bool:
    """True if the student ever had a subscription row (active or past)."""
    all_subs = getattr(user, "_all_subs", None)
    if all_subs is not None:
        return bool(all_subs)
    cache = getattr(user, "_prefetched_objects_cache", None)
    if cache is not None and "subscriptions" in cache:
        return bool(list(user.subscriptions.all()))
    return user.subscriptions.exists()


def _subscription_info(user):
    """Shared subscription summary — uses prefetched `_active_subs` when present.

    Medium #20: «منتهي» = had a plan that ended; «none» = never subscribed.
    """
    sub = user.active_subscription
    if not sub:
        status = "expired" if _had_any_subscription(user) else "none"
        return {
            "subscription_status": status,
            "subscription_plan": None,
            "subscription_plan_label": None,
            "subscription_start": None,
            "subscription_end": None,
            "subscription_days_remaining": 0,
        }
    return {
        "subscription_status": "active",
        "subscription_plan": sub.plan,
        "subscription_plan_label": sub.get_plan_display(),
        "subscription_start": sub.start_date,
        "subscription_end": sub.end_date,
        "subscription_days_remaining": sub.days_remaining,
    }


class GroupStudentSerializer(serializers.ModelSerializer):
    student_id = serializers.IntegerField(source="student.id", read_only=True)
    full_name = serializers.CharField(source="student.full_name", read_only=True)
    phone = serializers.CharField(source="student.phone", read_only=True)
    email = serializers.CharField(source="student.email", read_only=True)
    role = serializers.CharField(default="student", read_only=True)
    account_active = serializers.BooleanField(source="student.is_active", read_only=True)
    subscription = serializers.SerializerMethodField()
    subscription_status = serializers.SerializerMethodField()

    class Meta:
        model = GroupStudent
        fields = [
            "id",
            "student_id",
            "full_name",
            "phone",
            "email",
            "role",
            "account_active",
            "subscription",
            "subscription_status",
            "joined_at",
        ]

    def get_subscription(self, obj):
        info = _subscription_info(obj.student)
        obj._sub_cache = info
        return info

    def get_subscription_status(self, obj):
        info = getattr(obj, "_sub_cache", None)
        if info is None:
            info = _subscription_info(obj.student)
            obj._sub_cache = info
        return info["subscription_status"]


class GroupTeacherSerializer(serializers.ModelSerializer):
    teacher_id = serializers.IntegerField(source="teacher.id", read_only=True)
    full_name = serializers.CharField(source="teacher.full_name", read_only=True)
    phone = serializers.CharField(source="teacher.phone", read_only=True)
    email = serializers.CharField(source="teacher.email", read_only=True)
    role = serializers.CharField(default="teacher", read_only=True)
    account_active = serializers.BooleanField(source="teacher.is_active", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)

    class Meta:
        model = GroupTeacher
        fields = [
            "id",
            "teacher_id",
            "full_name",
            "phone",
            "email",
            "role",
            "account_active",
            "subject",
            "subject_name",
        ]


class StudyGroupSerializer(serializers.ModelSerializer):
    student_count = serializers.SerializerMethodField()
    active_count = serializers.SerializerMethodField()
    expired_count = serializers.SerializerMethodField()
    unsubscribed_count = serializers.SerializerMethodField()
    teachers = GroupTeacherSerializer(source="teacher_links", many=True, read_only=True)
    next_session = serializers.SerializerMethodField()

    class Meta:
        model = StudyGroup
        fields = [
            "id",
            "name",
            "description",
            "student_count",
            "active_count",
            "expired_count",
            "unsubscribed_count",
            "teachers",
            "next_session",
            "created_at",
        ]
        extra_kwargs = {
            "name": {
                "validators": [],  # custom validate_name (trim + iexact)
                "error_messages": {
                    "unique": "يوجد مجموعة بهذا الاسم بالفعل",
                },
            }
        }

    def validate_name(self, value):
        """Medium #19: reject duplicate group names (trimmed, case-insensitive)."""
        name = " ".join((value or "").split())
        if not name:
            raise serializers.ValidationError("اسم المجموعة مطلوب")
        qs = StudyGroup.objects.filter(name__iexact=name)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("يوجد مجموعة بهذا الاسم بالفعل")
        return name

    def get_next_session(self, obj):
        from django.utils import timezone
        from scheduling.models import Session

        row = (
            Session.objects.filter(group=obj, start_time__gte=timezone.now())
            .order_by("start_time")
            .first()
        )
        if not row:
            return None
        return {
            "id": row.id,
            "start_time": row.start_time,
            "subject_name": row.subject.name if row.subject_id else "",
            "title": row.display_title,
        }

    def get_student_count(self, obj):
        if hasattr(obj, "_student_count_ann"):
            return obj._student_count_ann
        # Prefetched: len() hits cache; .count() would hit DB again.
        return len(obj.student_links.all())

    def get_active_count(self, obj):
        if hasattr(obj, "_active_count_ann"):
            return obj._active_count_ann
        return sum(
            1 for link in obj.student_links.all() if link.student.has_active_subscription
        )

    def _ever_subscribed_count(self, obj):
        if hasattr(obj, "_ever_subscribed_ann"):
            return obj._ever_subscribed_ann
        return sum(
            1 for link in obj.student_links.all() if _had_any_subscription(link.student)
        )

    def get_expired_count(self, obj):
        """Had a subscription that is no longer active — not «never subscribed»."""
        return max(self._ever_subscribed_count(obj) - self.get_active_count(obj), 0)

    def get_unsubscribed_count(self, obj):
        """Never subscribed (medium #20: separate from expired)."""
        return max(self.get_student_count(obj) - self._ever_subscribed_count(obj), 0)


class AdminUserSerializer(serializers.ModelSerializer):
    """Used for the 'available users' pickers and account activation."""

    subscription = serializers.SerializerMethodField()
    taught_subject_name = serializers.CharField(
        source="taught_subject.name", read_only=True, default=""
    )
    account_subject_ids = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "phone",
            "email",
            "role",
            "is_active",
            "subscription",
            "taught_subject",
            "taught_subject_name",
            "account_subject_ids",
        ]

    def get_subscription(self, obj):
        return _subscription_info(obj)

    def get_account_subject_ids(self, obj):
        if getattr(obj, "role", None) != User.Role.TEACHER:
            return []
        from core.access import teacher_account_subject_ids

        return sorted(teacher_account_subject_ids(obj))
