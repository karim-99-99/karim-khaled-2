"""JWT auth that enforces one active session via auth_epoch claim."""

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken


class EpochJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        claim = validated_token.get("auth_epoch", 0)
        try:
            claim_i = int(claim)
        except (TypeError, ValueError):
            claim_i = 0
        current = int(getattr(user, "auth_epoch", 0) or 0)
        if claim_i != current:
            raise InvalidToken("تم تسجيل الدخول من جهاز آخر — أعد تسجيل الدخول.")
        return user
