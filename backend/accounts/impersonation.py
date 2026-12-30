"""Admin enters a teacher or the trial student without ending that account's session."""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from core.models import AdminAuditLog
from core.permissions import IsAdmin
from accounts.auth_session import stamp_token_epoch
from accounts.models import User
from accounts.serializers import UserSerializer


def issue_impersonation(admin, target):
    refresh = RefreshToken.for_user(target)
    refresh["role"] = target.role
    refresh["full_name"] = target.full_name
    refresh["via_admin"] = True
    refresh["impersonator_id"] = admin.id
    stamp_token_epoch(refresh, target)
    access = refresh.access_token
    access["role"] = target.role
    access["full_name"] = target.full_name
    access["via_admin"] = True
    access["impersonator_id"] = admin.id
    stamp_token_epoch(access, target)
    return str(access), str(refresh)


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_enter_user(request, user_id):
    target = User.objects.filter(id=user_id).first()
    if target is None:
        return Response({"detail": "الحساب غير موجود"}, status=404)
    if target.role == User.Role.ADMIN:
        return Response({"detail": "ما ينفعش الدخول على حساب أدمن"}, status=403)
    if target.role != User.Role.TEACHER:
        return Response({"detail": "الدخول متاح لحسابات المدرسين بس"}, status=403)
    if not target.is_active:
        return Response({"detail": "الحساب موقوف"}, status=400)
    access, refresh = issue_impersonation(request.user, target)
    AdminAuditLog.objects.create(
        actor=request.user,
        action="enter_account",
        detail={"target": target.id, "role": target.role, "via_admin": True},
    )
    return Response(
        {
            "access": access,
            "refresh": refresh,
            "user": UserSerializer(target).data,
            "impersonation": {"name": target.full_name, "role": target.role},
        }
    )
