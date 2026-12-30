from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .auth_session import bump_auth_epoch, stamp_token_epoch
from .phone import normalize_phone, phones_match_query, to_e164

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    has_active_subscription = serializers.BooleanField(read_only=True)
    taught_subject_name = serializers.CharField(
        source="taught_subject.name", read_only=True
    )
    teachable_subject_ids = serializers.SerializerMethodField()
    editable_subject_ids = serializers.SerializerMethodField()
    teacher_subject_roles = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    is_gold = serializers.SerializerMethodField()
    is_silver = serializers.SerializerMethodField()
    billing = serializers.SerializerMethodField()
    profile_complete = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "telegram_id",
            "telegram_username",
            "gender",
            "role",
            "region",
            "city",
            "school_name",
            "school_type",
            "guardian_phone",
            "taught_subject",
            "taught_subject_name",
            "teachable_subject_ids",
            "editable_subject_ids",
            "teacher_subject_roles",
            "has_active_subscription",
            "subscription_plan",
            "is_gold",
            "is_silver",
            "billing",
            "profile_complete",
            "created_at",
        ]
        read_only_fields = [
            "profile_complete",
            "id",
            "role",
            "email",
            "telegram_id",
            "telegram_username",
            "taught_subject",
            "taught_subject_name",
            "teachable_subject_ids",
            "editable_subject_ids",
            "teacher_subject_roles",
            "subscription_plan",
            "is_gold",
            "is_silver",
            "billing",
            "created_at",
        ]

    def get_subscription_plan(self, obj):
        from core.plans import active_plan_code

        return active_plan_code(obj)

    def get_is_gold(self, obj):
        from core.plans import is_gold_student

        return is_gold_student(obj)

    def get_is_silver(self, obj):
        from core.plans import is_silver_student

        return is_silver_student(obj)

    def get_billing(self, obj):
        from billing.plan_engine import access_message, quote_for
        from billing.trial import billing_payload

        if not getattr(obj, "is_student", False):
            return None
        payload = billing_payload(obj) or {}
        payload.update(access_message(obj))
        payload["quote"] = quote_for(obj)
        return payload

    def get_editable_subject_ids(self, obj):
        from core.access import teacher_can_edit_content, teacher_subject_ids

        if getattr(obj, "is_admin_role", False):
            from catalog.models import Subject

            return list(Subject.objects.values_list("id", flat=True))
        return [
            sid
            for sid in teacher_subject_ids(obj)
            if teacher_can_edit_content(obj, sid)
        ]

    def get_teacher_subject_roles(self, obj):
        from core.access import teacher_role_for_subject, teacher_subject_ids

        if getattr(obj, "is_admin_role", False):
            from catalog.models import Subject

            return {
                str(sid): "main"
                for sid in Subject.objects.values_list("id", flat=True)
            }
        out = {}
        for sid in teacher_subject_ids(obj):
            role = teacher_role_for_subject(obj, sid)
            if role:
                out[str(sid)] = role
        return out

    def get_teachable_subject_ids(self, obj):
        from core.access import teacher_subject_ids

        if getattr(obj, "is_admin_role", False):
            from catalog.models import Subject

            return list(Subject.objects.values_list("id", flat=True))
        if not getattr(obj, "is_teacher", False):
            return []
        return sorted(teacher_subject_ids(obj))


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=6)
    new_password_confirm = serializers.CharField(write_only=True, min_length=6)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "كلمة المرور الجديدة غير متطابقة"}
            )
        return attrs

    def validate_old_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("كلمة المرور الحالية غير صحيحة")
        return value


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)
    first_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    middle_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    last_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    guardian_phone = serializers.CharField(
        required=False, allow_blank=True, default=""
    )

    class Meta:
        model = User
        fields = [
            "full_name",
            "first_name",
            "middle_name",
            "last_name",
            "phone",
            "guardian_phone",
            "gender",
            "email",
            "password",
            "region",
            "city",
            "school_name",
            "school_type",
        ]
        extra_kwargs = {
            "email": {"validators": []},
            "gender": {"required": True, "allow_blank": False},
            "school_type": {"required": True, "allow_blank": False},
        }

    def validate_email(self, value):
        value = (value or "").strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("الإيميل مسجّل قبل كده")
        return value

    def validate_phone(self, value):
        normalized = normalize_phone(value)
        if not (normalized.startswith("05") and len(normalized) == 10):
            raise serializers.ValidationError("رقم الجوال لازم يكون 9 أرقام ويبدأ بـ 5")
        for candidate in phones_match_query(value):
            if User.objects.filter(phone=candidate).exists():
                raise serializers.ValidationError("رقم الجوال مسجل بالفعل")
        if User.objects.filter(phone=normalized).exists():
            raise serializers.ValidationError("رقم الجوال مسجل بالفعل")
        return normalized

    def validate_guardian_phone(self, value):
        if not value:
            return ""
        normalized = normalize_phone(value)
        if len(normalized) < 10:
            raise serializers.ValidationError("رقم جوال ولي الأمر غير صحيح")
        return normalized

    def validate_region(self, value):
        if not (value or "").strip():
            raise serializers.ValidationError("المنطقة مطلوبة")
        return value.strip()

    def validate_city(self, value):
        if not (value or "").strip():
            raise serializers.ValidationError("المدينة مطلوبة")
        return value.strip()

    def validate_school_name(self, value):
        if not (value or "").strip():
            raise serializers.ValidationError("اسم المدرسة مطلوب")
        return value.strip()

    def validate_school_type(self, value):
        allowed = {User.SchoolType.GOVERNMENT, User.SchoolType.PRIVATE}
        if value not in allowed:
            raise serializers.ValidationError("اختر نوع المدرسة")
        return value

    def validate_gender(self, value):
        if value not in {User.Gender.MALE, User.Gender.FEMALE}:
            raise serializers.ValidationError("اختر الجنس")
        return value

    def validate(self, attrs):
        first = (attrs.pop("first_name", "") or "").strip()
        middle = (attrs.pop("middle_name", "") or "").strip()
        last = (attrs.pop("last_name", "") or "").strip()
        full = (attrs.get("full_name") or "").strip()
        if first or middle or last:
            attrs["full_name"] = " ".join(part for part in (first, middle, last) if part)
        elif not full:
            raise serializers.ValidationError({"full_name": "الاسم مطلوب"})
        parts = [part for part in (attrs.get("full_name") or "").split() if part]
        if len(parts) < 3:
            raise serializers.ValidationError({"full_name": "الاسم الثلاثي مطلوب"})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        phone = validated_data.get("phone") or ""
        guardian = validated_data.get("guardian_phone") or ""
        if phone:
            validated_data["phone"] = to_e164(phone) or phone
        if guardian:
            validated_data["guardian_phone"] = to_e164(guardian) or guardian
        from django.utils import timezone

        validated_data["terms_accepted_at"] = timezone.now()
        user = User.objects.create_user(
            password=password, role=User.Role.STUDENT, **validated_data
        )
        return user


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds user profile info to the login response."""

    @classmethod
    def get_token(cls, user):
        bump_auth_epoch(user)
        token = super().get_token(user)
        token["role"] = user.role
        token["full_name"] = user.full_name
        stamp_token_epoch(token, user)
        return token

    def validate(self, attrs):
        email = (attrs.get(self.username_field) or attrs.get("email") or "").strip()
        if email:
            email = email.lower()
            attrs[self.username_field] = email
            attrs["email"] = email
        blocked = User.objects.filter(email__iexact=email, is_test_student=True).first()
        if blocked:
            raise serializers.ValidationError(
                {"detail": "الحساب التجريبي يدخل من لوحة المدير بس"}
            )
        banned = User.objects.filter(
            email__iexact=email, is_active=False
        ).first()
        if banned:
            raise serializers.ValidationError(
                {"detail": "تم إيقاف حسابك، برجاء التواصل مع الإدارة."}
            )
        data = super().validate(attrs)
        # Access token from refresh.access_token does not copy custom claims.
        access = AccessToken(data["access"])
        stamp_token_epoch(access, self.user)
        access["role"] = self.user.role
        access["full_name"] = self.user.full_name
        data["access"] = str(access)
        data["user"] = UserSerializer(self.user).data
        return data


class EpochTokenRefreshSerializer(TokenRefreshSerializer):
    """Keep auth_epoch on rotated refresh + new access (required #8)."""

    def validate(self, attrs):
        old_refresh = RefreshToken(attrs["refresh"])
        epoch = old_refresh.get("auth_epoch", 0)
        try:
            epoch_i = int(epoch)
        except (TypeError, ValueError):
            epoch_i = 0
        user = User.objects.filter(pk=old_refresh.get("user_id")).only(
            "auth_epoch", "is_active"
        ).first()
        # A newer login bumps auth_epoch. The previous refresh must die too,
        # otherwise the old device keeps minting access tokens that every API rejects.
        if (
            user is None
            or not user.is_active
            or int(user.auth_epoch or 0) != epoch_i
        ):
            raise InvalidToken("تم تسجيل الدخول من جهاز آخر — أعد تسجيل الدخول.")
        data = super().validate(attrs)
        access = AccessToken(data["access"])
        access["auth_epoch"] = epoch
        if "role" in old_refresh:
            access["role"] = old_refresh["role"]
        if "full_name" in old_refresh:
            access["full_name"] = old_refresh["full_name"]
        if old_refresh.get("via_admin"):
            access["via_admin"] = True
            access["impersonator_id"] = old_refresh.get("impersonator_id")
        data["access"] = str(access)
        if "refresh" in data:
            new_refresh = RefreshToken(data["refresh"])
            new_refresh["auth_epoch"] = epoch
            if "role" in old_refresh:
                new_refresh["role"] = old_refresh["role"]
            if "full_name" in old_refresh:
                new_refresh["full_name"] = old_refresh["full_name"]
            if old_refresh.get("via_admin"):
                new_refresh["via_admin"] = True
                new_refresh["impersonator_id"] = old_refresh.get("impersonator_id")
            data["refresh"] = str(new_refresh)
        return data
