from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import redirect
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .telegram_oidc import (
    complete_telegram_login,
    complete_telegram_widget,
    frontend_origin_for_redirect,
    start_telegram_oauth,
    telegram_configured,
)


def _error_message(code: str) -> str:
    messages = {
        "TELEGRAM_NOT_CONFIGURED": "تسجيل تيليجرام غير مفعّل على السيرفر",
        "INVALID_REDIRECT_URI": "رابط العودة غير مسموح",
        "REDIRECT_URI_NOT_REGISTERED": (
            "رابط العودة غير مسجّل عند تيليجرام. من @BotFather → البوت → Login Widget "
            "أضف بالضبط: https://www.maramedu.com/auth/telegram/callback "
            "وhttps://maramedu.com/auth/telegram/callback ثم فعّل OpenID Connect."
        ),
        "INVALID_STATE": "انتهت صلاحية تسجيل تيليجرام — أعد المحاولة",
        "ACCOUNT_DISABLED": "تم إيقاف حسابك، برجاء التواصل مع الإدارة.",
        "INVALID_WIDGET": "بيانات تيليجرام غير مكتملة",
        "INVALID_WIDGET_HASH": "تعذّر التحقق من بيانات تيليجرام",
        "WIDGET_EXPIRED": "انتهت صلاحية تسجيل تيليجرام — أعد المحاولة",
        "MISSING_WIDGET": "بيانات تيليجرام غير مكتملة",
        "MISSING_USER_ID": "تعذّر قراءة حساب تيليجرام",
        "MISSING_ID_TOKEN": "تعذّر إكمال تسجيل تيليجرام",
    }
    if code in messages:
        return messages[code]
    if code.startswith("TOKEN_EXCHANGE_FAILED"):
        return "فشل التحقق من تيليجرام — أعد المحاولة"
    if code.startswith("ALREADY_CONSUMED:"):
        return "تم تسجيل الدخول بالفعل"
    return "فشل تسجيل تيليجرام"


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def telegram_status(request):
    return Response(
        {
            "enabled": telegram_configured(),
            "client_id": bool((settings.TELEGRAM_CLIENT_ID or settings.TELEGRAM_BOT_TOKEN)),
        }
    )


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def telegram_start(request):
    """
    Hadafak-style: return Telegram OAuth URL for a popup window.
    Body: { redirect_uri: "https://frontend/auth/telegram/callback" }
    """
    redirect_uri = (request.data.get("redirect_uri") or "").strip()
    if not redirect_uri:
        return Response(
            {"success": False, "error": "redirect_uri مطلوب"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        data = start_telegram_oauth(redirect_uri)
    except ValueError as exc:
        code = str(exc)
        return Response(
            {"success": False, "error": _error_message(code)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(data)


def _telegram_error_redirect(redirect_uri: str, message: str):
    origin = frontend_origin_for_redirect(redirect_uri)
    query = urlencode({"telegram_error": message})
    return redirect(f"{origin}/login?{query}")


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def telegram_begin(request):
    """
    Same-tab Telegram start. The browser navigates here on click, so phones
    are not blocked by popup rules that apply after an async API call.
    """
    redirect_uri = (request.GET.get("redirect_uri") or "").strip()
    if not redirect_uri:
        return _telegram_error_redirect("", "redirect_uri مطلوب")
    try:
        data = start_telegram_oauth(redirect_uri)
    except ValueError as exc:
        return _telegram_error_redirect(redirect_uri, _error_message(str(exc)))
    return redirect(data["url"])


@api_view(["POST", "GET"])
@permission_classes([permissions.AllowAny])
def telegram_complete(request):
    """
    Exchange OIDC code+state (or Login Widget fallback) for app JWT.
    """
    data = request.data if request.method == "POST" else request.GET
    code = (data.get("code") or "").strip()
    state = (data.get("state") or "").strip()
    widget = data.get("widget") if isinstance(data.get("widget"), dict) else None
    tg_auth_result = (
        data.get("tg_auth_result") or data.get("tgAuthResult") or ""
    )
    if isinstance(tg_auth_result, str):
        tg_auth_result = tg_auth_result.strip()
    else:
        tg_auth_result = ""

    try:
        if code and state:
            tokens = complete_telegram_login(code=code, state=state)
        elif widget or tg_auth_result:
            tokens = complete_telegram_widget(
                widget=widget, tg_auth_result=tg_auth_result
            )
        else:
            return Response(
                {"detail": "بيانات تيليجرام غير مكتملة"},
                status=status.HTTP_400_BAD_REQUEST,
            )
    except ValueError as exc:
        msg = str(exc)
        http_status = (
            status.HTTP_403_FORBIDDEN
            if msg == "ACCOUNT_DISABLED"
            else status.HTTP_400_BAD_REQUEST
        )
        return Response({"detail": _error_message(msg)}, status=http_status)
    except Exception:
        return Response(
            {"detail": "فشل تسجيل تيليجرام"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "access_token": tokens["access"],
            "access": tokens["access"],
            "refresh": tokens["refresh"],
            "user": tokens["user"],
        }
    )
