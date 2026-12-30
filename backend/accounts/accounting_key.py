"""Read-only API key for the accounting system. Independent of the admin browser session."""

from __future__ import annotations

import hashlib
import secrets

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from accounts.models import AccountingReadKey, User
from billing.models import Payment, Subscription
from core.permissions import IsAdmin
from groups.models import StudyGroup


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class AccountingKeyAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw = request.headers.get("X-Accounting-Key") or ""
        if not raw:
            return None
        row = AccountingReadKey.objects.filter(key_hash=_hash(raw), revoked_at__isnull=True).first()
        if row is None:
            raise AuthenticationFailed("مفتاح القراءة غير صالح")
        user = User.objects.filter(role=User.Role.ADMIN, is_active=True).order_by("id").first()
        if user is None:
            raise AuthenticationFailed("مفتاح القراءة غير صالح")
        request.accounting_read = True
        return (user, row)


class AccountingReadOnly(BasePermission):
    def has_permission(self, request, view):
        if not getattr(request, "accounting_read", False):
            return False
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            raise PermissionDenied("مفتاح القراءة للقراءة فقط")
        return True


def _active_key():
    return AccountingReadKey.objects.filter(revoked_at__isnull=True).order_by("-id").first()


@api_view(["GET", "POST"])
@permission_classes([IsAdmin])
def admin_accounting_key(request):
    current = _active_key()
    if request.method == "GET":
        return Response(
            {
                "active": bool(current),
                "prefix": current.prefix if current else "",
                "created_at": current.created_at.isoformat() if current else None,
            }
        )
    if current:
        current.revoked_at = timezone.now()
        current.save(update_fields=["revoked_at"])
    raw = "acct_" + secrets.token_urlsafe(24)
    row = AccountingReadKey.objects.create(
        prefix=raw[:10],
        key_hash=_hash(raw),
        created_by=request.user,
    )
    return Response({"key": raw, "prefix": row.prefix, "shown_once": True}, status=201)


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_accounting_key_revoke(request):
    current = _active_key()
    if not current:
        return Response({"detail": "مفيش مفتاح شغال"}, status=400)
    current.revoked_at = timezone.now()
    current.save(update_fields=["revoked_at"])
    return Response({"status": "revoked"})


def _guard(request):
    if request.method not in ("GET", "HEAD"):
        raise PermissionDenied("مفتاح القراءة للقراءة فقط")


@api_view(["GET", "POST", "PATCH", "DELETE"])
@authentication_classes([AccountingKeyAuthentication])
@permission_classes([AccountingReadOnly])
def accounting_students(request):
    _guard(request)
    rows = [
        {"id": user.id, "full_name": user.full_name, "is_active": user.is_active}
        for user in User.objects.filter(role=User.Role.STUDENT, is_test_student=False).order_by("id")
    ]
    return Response({"students": rows})


@api_view(["GET", "POST", "PATCH", "DELETE"])
@authentication_classes([AccountingKeyAuthentication])
@permission_classes([AccountingReadOnly])
def accounting_subscriptions(request):
    _guard(request)
    rows = [
        {
            "id": row.id,
            "student": row.student_id,
            "plan": row.plan,
            "start_date": row.start_date.isoformat(),
            "end_date": row.end_date.isoformat(),
        }
        for row in Subscription.objects.filter(student__is_test_student=False).order_by("id")
    ]
    return Response({"subscriptions": rows})


@api_view(["GET", "POST", "PATCH", "DELETE"])
@authentication_classes([AccountingKeyAuthentication])
@permission_classes([AccountingReadOnly])
def accounting_payments(request):
    _guard(request)
    rows = [
        {
            "id": row.id,
            "student": row.student_id,
            "amount": str(row.amount),
            "method": row.method,
            "status": row.status,
            "is_test": row.is_test,
            "paid_at": row.paid_at.isoformat() if row.paid_at else None,
            "gateway_reference": row.gateway_reference,
        }
        for row in Payment.objects.filter(student__is_test_student=False).order_by("id")
    ]
    return Response({"payments": rows})


@api_view(["GET", "POST", "PATCH", "DELETE"])
@authentication_classes([AccountingKeyAuthentication])
@permission_classes([AccountingReadOnly])
def accounting_groups(request):
    _guard(request)
    rows = [{"id": row.id, "name": row.name} for row in StudyGroup.objects.order_by("id")]
    return Response({"groups": rows})
