"""Single active login session per account (required change #8)."""

from django.contrib.auth import get_user_model
from django.db.models import F

User = get_user_model()


def bump_auth_epoch(user) -> int:
    """Invalidate prior JWTs by advancing the user's auth_epoch."""
    User.objects.filter(pk=user.pk).update(auth_epoch=F("auth_epoch") + 1)
    user.refresh_from_db(fields=["auth_epoch"])
    return int(user.auth_epoch or 0)


def stamp_token_epoch(token, user) -> None:
    token["auth_epoch"] = int(getattr(user, "auth_epoch", 0) or 0)
