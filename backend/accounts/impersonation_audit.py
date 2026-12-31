"""Record writes made while an admin is inside another account."""

from rest_framework_simplejwt.tokens import AccessToken

from core.models import AdminAuditLog


class ImpersonationAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return response
        if response.status_code >= 400:
            return response
        header = request.META.get("HTTP_AUTHORIZATION") or ""
        if not header.startswith("Bearer "):
            return response
        try:
            token = AccessToken(header.split(" ", 1)[1])
        except Exception:
            return response
        if not token.get("via_admin"):
            return response
        AdminAuditLog.objects.create(
            actor_id=token.get("impersonator_id") or None,
            action="via_admin_edit",
            detail={
                "path": request.path,
                "method": request.method,
                "as_user": token.get("user_id"),
                "via_admin": True,
            },
        )
        return response
