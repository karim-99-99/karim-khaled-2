"""Signed-out password reset by email link or Telegram code."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import PasswordResetChallenge, User
from .parent_telegram import send_telegram_message

logger = logging.getLogger(__name__)

GENERIC_DETAIL = "إذا كان الحساب موجودًا، أرسلنا تعليمات إعادة التعيين."


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _frontend_base(request=None) -> str:
    origin = ""
    if request is not None:
        origin = (request.headers.get("Origin") or "").rstrip("/")
    if origin.startswith("http://") or origin.startswith("https://"):
        return origin
    return (getattr(settings, "SITE_URL", "") or "https://www.maramedu.com").rstrip("/")


def _send_email_link(user: User, request=None) -> None:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{_frontend_base(request)}/reset-password?uid={uid}&token={token}"
    send_mail(
        "إعادة تعيين كلمة المرور",
        f"لإعادة تعيين كلمة المرور افتح الرابط:\n{link}\nالرابط صالح لمدة ساعة.",
        getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@maramedu.com"),
        [user.email],
        fail_silently=True,
    )
    if settings.DEBUG:
        logger.warning("password reset link for %s: %s", user.email, link)


def _send_telegram_code(user: User) -> None:
    code = f"{secrets.randbelow(1000000):06d}"
    PasswordResetChallenge.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    PasswordResetChallenge.objects.create(
        user=user,
        code_hash=_hash_code(code),
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    send_telegram_message(
        user.telegram_id,
        f"كود إعادة تعيين كلمة المرور في مرام: {code}\nالكود صالح 15 دقيقة.",
    )
    if settings.DEBUG:
        logger.warning("password reset telegram code issued for user %s", user.id)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def request_password_reset(request):
    email = str(request.data.get("email") or "").strip().lower()
    user = User.objects.filter(email__iexact=email, is_active=True).first() if email else None
    if user:
        if user.telegram_id:
            _send_telegram_code(user)
        if user.email and not user.email.endswith("@telegram.oauth.local"):
            _send_email_link(user, request)
    return Response({"detail": GENERIC_DETAIL})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def confirm_password_reset(request):
    new_password = str(request.data.get("new_password") or "")
    if len(new_password) < 6:
        return Response(
            {"detail": "كلمة المرور قصيرة"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = None
    token = str(request.data.get("token") or "").strip()
    uid = str(request.data.get("uid") or "").strip()
    code = str(request.data.get("code") or "").strip()
    email = str(request.data.get("email") or "").strip().lower()

    if uid and token:
        try:
            user_id = urlsafe_base64_decode(uid).decode("utf-8")
            user = User.objects.filter(pk=user_id, is_active=True).first()
        except Exception:
            user = None
        if not user or not default_token_generator.check_token(user, token):
            return Response(
                {"detail": "رابط إعادة التعيين غير صالح"},
                status=status.HTTP_400_BAD_REQUEST,
            )
    elif email and code:
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        challenge = None
        if user:
            challenge = (
                PasswordResetChallenge.objects.filter(
                    user=user,
                    used_at__isnull=True,
                    expires_at__gte=timezone.now(),
                    code_hash=_hash_code(code),
                )
                .order_by("-created_at")
                .first()
            )
        if not user or not challenge:
            return Response(
                {"detail": "الكود غير صحيح أو انتهت صلاحيته"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        challenge.used_at = timezone.now()
        challenge.save(update_fields=["used_at"])
    else:
        return Response(
            {"detail": "بيانات إعادة التعيين ناقصة"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user.set_password(new_password)
    user.save(update_fields=["password"])
    return Response({"detail": "تم تغيير كلمة المرور. تقدر تسجّل الدخول الآن."})
