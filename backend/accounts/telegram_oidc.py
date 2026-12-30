"""Telegram OIDC login helpers (popup flow like hadafak-ehab)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import jwt
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from jwt import PyJWKClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import TelegramOAuthState, User
from .phone import normalize_phone, phones_match_query, to_e164
from .serializers import UserSerializer

TELEGRAM_AUTH = "https://oauth.telegram.org/auth"
TELEGRAM_TOKEN = "https://oauth.telegram.org/token"
TELEGRAM_JWKS = "https://oauth.telegram.org/.well-known/jwks.json"
WIDGET_MAX_AGE_SECONDS = 86400


def telegram_client_id() -> str:
    cid = (settings.TELEGRAM_CLIENT_ID or "").strip()
    if cid:
        return cid
    token = (settings.TELEGRAM_BOT_TOKEN or "").strip()
    if ":" in token:
        return token.split(":", 1)[0]
    return ""


def telegram_client_secret() -> str:
    # Must be BotFather → Web Login → Client Secret (NOT the bot token).
    return (settings.TELEGRAM_CLIENT_SECRET or "").strip()


def telegram_bot_token() -> str:
    return (settings.TELEGRAM_BOT_TOKEN or "").strip()


def telegram_bot_id() -> str:
    token = telegram_bot_token()
    if ":" in token:
        return token.split(":", 1)[0]
    cid = telegram_client_id()
    return cid if cid.isdigit() else ""


def telegram_configured() -> bool:
    return bool(telegram_client_id() and telegram_client_secret())


def _b64url_sha256(value: str) -> str:
    digest = hashlib.sha256(value.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _origin_from_redirect(redirect_uri: str) -> str:
    parts = urlsplit(redirect_uri.strip())
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}"


def frontend_origin_for_redirect(redirect_uri: str) -> str:
    """Return a safe site origin for Telegram error redirects."""
    origin = _origin_from_redirect(redirect_uri).rstrip("/")
    allowed = {
        u.rstrip("/")
        for u in (settings.TELEGRAM_ALLOWED_REDIRECT_URIS or [])
        if u
    }
    cors = {o.rstrip("/") for o in settings.CORS_ALLOWED_ORIGINS}
    if origin and (
        any(item.startswith(origin + "/") or item == origin for item in allowed)
        or origin in cors
    ):
        return origin
    return (settings.SITE_URL or "https://maramedu.com").rstrip("/")


def _preflight_telegram_auth_url(url: str) -> None:
    """
    Telegram returns plain text "redirect_uri required" when the callback URL
    is missing from BotFather → Login Widget → Allowed / Redirect URIs.
    Catch that before sending the user to a blank oauth.telegram.org page.
    """
    try:
        req = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; MaramAuthPreflight/1.0)",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            },
            method="GET",
        )
        with urlopen(req, timeout=6) as resp:
            body = resp.read(512).decode("utf-8", "replace").strip().lower()
    except Exception:
        # Network blip / Telegram down: do not block login.
        return
    if "redirect_uri required" in body:
        raise ValueError("REDIRECT_URI_NOT_REGISTERED")
    if body in {"bot_id required", "origin required", "deprecated"}:
        raise ValueError("REDIRECT_URI_NOT_REGISTERED")


def purge_stale_telegram_oauth_states() -> int:
    """Drop expired login attempts and old completed rows so the table cannot grow forever."""
    now = timezone.now()
    expired, _ = TelegramOAuthState.objects.filter(
        consumed_at__isnull=True,
        expires_at__lt=now,
    ).delete()
    old_done, _ = TelegramOAuthState.objects.filter(
        consumed_at__lt=now - timedelta(days=1),
    ).delete()
    return int(expired or 0) + int(old_done or 0)


def start_telegram_oauth(redirect_uri: str) -> dict:
    if not telegram_configured():
        raise ValueError("TELEGRAM_NOT_CONFIGURED")

    purge_stale_telegram_oauth_states()

    allowed = [
        u.rstrip("/")
        for u in (settings.TELEGRAM_ALLOWED_REDIRECT_URIS or [])
        if u
    ]
    redirect_uri = redirect_uri.strip()
    if allowed and redirect_uri.rstrip("/") not in allowed:
        # also allow any URI whose origin matches CORS frontend list
        origins = [o.rstrip("/") for o in settings.CORS_ALLOWED_ORIGINS]
        if not any(
            redirect_uri.startswith(o + "/") or redirect_uri.rstrip("/") == o
            for o in origins
        ):
            raise ValueError("INVALID_REDIRECT_URI")

    code_verifier = secrets.token_urlsafe(64)
    code_challenge = _b64url_sha256(code_verifier)
    state = secrets.token_urlsafe(24)

    TelegramOAuthState.objects.create(
        state=state,
        code_verifier=code_verifier,
        redirect_uri=redirect_uri,
        expires_at=timezone.now() + timedelta(minutes=30),
    )

    # Clean OIDC only. Passing bot_id/origin makes Telegram fall back to the
    # legacy Login Widget and ignore redirect_uri (shows "redirect_uri required").
    params = {
        "client_id": telegram_client_id(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid profile phone",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    url = f"{TELEGRAM_AUTH}?{urlencode(params)}"
    host = (urlsplit(redirect_uri).hostname or "").lower()
    # BotFather rejects localhost; skip preflight so local/dev still opens Telegram.
    if host not in {"localhost", "127.0.0.1", "0.0.0.0"}:
        _preflight_telegram_auth_url(url)
    return {
        "success": True,
        "url": url,
        "state": state,
        "redirect_uri": redirect_uri,
    }


def _basic_auth_header(client_id: str, client_secret: str) -> str:
    raw = f"{client_id}:{client_secret}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _token_exchange_error(exc: Exception) -> ValueError:
    detail = str(exc)
    if isinstance(exc, HTTPError):
        try:
            body = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            body = ""
        if body:
            detail = f"{exc} {body}"
    return ValueError(f"TOKEN_EXCHANGE_FAILED:{detail}")


def exchange_telegram_code(*, code: str, state: str) -> dict:
    """
    Exchange authorization code for ID token claims.
    Caller must serialize access to the PKCE row (see complete_telegram_login).
    """
    row = TelegramOAuthState.objects.filter(state=state).first()
    if not row:
        raise ValueError("INVALID_STATE")
    if row.consumed_user_id:
        raise ValueError(f"ALREADY_CONSUMED:{row.consumed_user_id}")
    if row.consumed_at and not row.consumed_user_id:
        raise ValueError("INVALID_STATE")
    if row.is_expired:
        row.delete()
        raise ValueError("INVALID_STATE")

    body = urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": row.redirect_uri,
            "client_id": telegram_client_id(),
            "code_verifier": row.code_verifier,
        }
    ).encode("utf-8")

    req = Request(
        TELEGRAM_TOKEN,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": _basic_auth_header(
                telegram_client_id(), telegram_client_secret()
            ),
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        # Keep PKCE state so the user can retry once after a transient failure.
        raise _token_exchange_error(exc) from exc

    id_token = payload.get("id_token")
    if not id_token:
        raise ValueError("MISSING_ID_TOKEN")

    jwks = PyJWKClient(TELEGRAM_JWKS)
    signing_key = jwks.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=["RS256", "ES256"],
        audience=telegram_client_id(),
        issuer="https://oauth.telegram.org",
        leeway=120,
        options={"require": ["exp", "iat", "sub"]},
    )
    # Attach row id so caller can mark consumed after user upsert.
    claims["_oauth_state_id"] = row.pk
    return claims


def mark_oauth_state_consumed(*, state_id: int, user: User) -> None:
    TelegramOAuthState.objects.filter(pk=state_id).update(
        consumed_user=user,
        consumed_at=timezone.now(),
    )


def _tokens_for_consumed_user(user: User | None) -> dict:
    if not user:
        raise ValueError("INVALID_STATE")
    if not user.is_active:
        raise ValueError("ACCOUNT_DISABLED")
    # Replay of the same login must not bump auth_epoch — popup + opener
    # both complete, and a second bump would invalidate the first JWT.
    return issue_tokens(user, bump=False)


def complete_telegram_login(*, code: str, state: str) -> dict:
    """Full login: exchange code → upsert user → JWT (idempotent)."""
    with transaction.atomic():
        row = (
            TelegramOAuthState.objects.select_for_update()
            .filter(state=state)
            .first()
        )
        if row and row.consumed_user_id:
            return _tokens_for_consumed_user(row.consumed_user)
        if row and row.consumed_at and not row.consumed_user_id:
            raise ValueError("INVALID_STATE")

        try:
            claims = exchange_telegram_code(code=code, state=state)
        except ValueError as exc:
            msg = str(exc)
            if msg.startswith("ALREADY_CONSUMED:"):
                user_id = int(msg.split(":", 1)[1])
                user = User.objects.filter(pk=user_id).first()
                return _tokens_for_consumed_user(user)
            raise

        state_id = claims.pop("_oauth_state_id", None)
        user = upsert_telegram_user_from_claims(claims)
        if not user.is_active:
            raise ValueError("ACCOUNT_DISABLED")
        if state_id:
            mark_oauth_state_consumed(state_id=state_id, user=user)
        return issue_tokens(user, bump=True)


def _b64url_decode(raw: str) -> bytes:
    padded = raw.replace("-", "+").replace("_", "/")
    padded += "=" * ((4 - len(padded) % 4) % 4)
    return base64.b64decode(padded.encode("ascii"))


def decode_tg_auth_result(raw: str) -> dict:
    text = (raw or "").strip()
    if not text:
        raise ValueError("MISSING_WIDGET")
    try:
        payload = json.loads(_b64url_decode(text).decode("utf-8"))
    except Exception as exc:
        raise ValueError("INVALID_WIDGET") from exc
    if not isinstance(payload, dict):
        raise ValueError("INVALID_WIDGET")
    return payload


def verify_telegram_widget(data: dict) -> dict:
    """Verify Telegram Login Widget payload (HMAC of bot token)."""
    token = telegram_bot_token()
    if not token:
        raise ValueError("TELEGRAM_NOT_CONFIGURED")
    if not isinstance(data, dict):
        raise ValueError("INVALID_WIDGET")

    received_hash = str(data.get("hash") or "").strip().lower()
    if not received_hash:
        raise ValueError("INVALID_WIDGET_HASH")

    check_fields = {
        str(k): "" if v is None else str(v)
        for k, v in data.items()
        if k != "hash"
    }
    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(check_fields.items())
    )
    secret_key = hashlib.sha256(token.encode("utf-8")).digest()
    calc = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(calc, received_hash):
        raise ValueError("INVALID_WIDGET_HASH")

    try:
        auth_date = int(data.get("auth_date") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("WIDGET_EXPIRED") from exc
    now = int(timezone.now().timestamp())
    if auth_date <= 0 or abs(now - auth_date) > WIDGET_MAX_AGE_SECONDS:
        raise ValueError("WIDGET_EXPIRED")
    return data


def complete_telegram_widget(*, widget: dict | None = None, tg_auth_result: str = "") -> dict:
    """Fallback when Telegram returns #tgAuthResult instead of an OIDC code."""
    data = widget if isinstance(widget, dict) and widget else None
    if data is None:
        data = decode_tg_auth_result(tg_auth_result)
    verify_telegram_widget(data)

    first = (data.get("first_name") or "").strip()
    last = (data.get("last_name") or "").strip()
    username = (data.get("username") or data.get("preferred_username") or "").strip()
    claims = {
        "id": data.get("id"),
        "sub": data.get("id"),
        "given_name": first,
        "family_name": last,
        "name": (data.get("name") or f"{first} {last}").strip(),
        "preferred_username": username,
        "phone_number": data.get("phone_number") or data.get("phone") or "",
    }
    widget_key = str(data.get("hash") or "").strip().lower()
    with transaction.atomic():
        row = (
            TelegramOAuthState.objects.select_for_update()
            .filter(state=widget_key)
            .first()
            if widget_key
            else None
        )
        if row and row.consumed_user_id:
            return _tokens_for_consumed_user(row.consumed_user)

        user = upsert_telegram_user_from_claims(claims)
        if not user.is_active:
            raise ValueError("ACCOUNT_DISABLED")
        if widget_key:
            if row:
                mark_oauth_state_consumed(state_id=row.pk, user=user)
            else:
                try:
                    with transaction.atomic():
                        TelegramOAuthState.objects.create(
                            state=widget_key,
                            code_verifier="widget",
                            redirect_uri="https://oauth.telegram.org/widget",
                            expires_at=timezone.now() + timedelta(hours=24),
                            consumed_user=user,
                            consumed_at=timezone.now(),
                        )
                except IntegrityError:
                    raced = TelegramOAuthState.objects.filter(state=widget_key).first()
                    if raced and raced.consumed_user_id:
                        return _tokens_for_consumed_user(raced.consumed_user)
        return issue_tokens(user, bump=True)


def _phone_from_claims(claims: dict) -> str | None:
    raw = (claims.get("phone_number") or claims.get("phone") or "").strip()
    if not raw:
        return None
    stored = to_e164(raw) or normalize_phone(raw) or raw
    return stored or None


def _can_set_phone(user: User | None, phone: str) -> bool:
    variants = set(phones_match_query(phone) or [])
    variants.add(phone)
    qs = User.objects.filter(phone__in=[v for v in variants if v])
    if user is not None:
        qs = qs.exclude(pk=user.pk)
    return not qs.exists()


def _find_user_by_phone(phone: str) -> User | None:
    variants = [v for v in (phones_match_query(phone) or []) if v]
    if phone and phone not in variants:
        variants.append(phone)
    if not variants:
        return None
    return (
        User.objects.filter(phone__in=variants)
        .filter(telegram_id__isnull=True)
        .first()
        or User.objects.filter(phone__in=variants, telegram_id="")
        .first()
    )


def upsert_telegram_user_from_claims(claims: dict) -> User:
    tg_id = str(claims.get("id") or claims.get("sub") or "").strip()
    if not tg_id:
        raise ValueError("MISSING_USER_ID")

    name = (claims.get("name") or "").strip()
    given = (claims.get("given_name") or "").strip()
    family = (claims.get("family_name") or "").strip()
    username = (claims.get("preferred_username") or "").strip()
    full_name = name or f"{given} {family}".strip() or username or f"Telegram {tg_id}"
    phone = _phone_from_claims(claims)

    user = User.objects.filter(telegram_id=tg_id).first()
    if not user and phone:
        user = _find_user_by_phone(phone)

    if user:
        changed = []
        if user.telegram_id != tg_id:
            user.telegram_id = tg_id
            changed.append("telegram_id")
        if full_name and user.full_name != full_name:
            user.full_name = full_name
            changed.append("full_name")
        if username and user.telegram_username != username:
            user.telegram_username = username
            changed.append("telegram_username")
        if phone and user.phone != phone and _can_set_phone(user, phone):
            user.phone = phone
            changed.append("phone")
        if changed:
            user.save(update_fields=changed)
        _start_student_free_trial(user)
        return user

    email = f"tg_{tg_id}@telegram.oauth.local"
    user = User(
        email=email,
        full_name=full_name,
        phone=phone if phone and _can_set_phone(None, phone) else None,
        telegram_id=tg_id,
        telegram_username=username,
        role=User.Role.STUDENT,
        is_active=True,
    )
    user.set_unusable_password()
    try:
        user.save()
    except Exception:
        # Race on unique phone/email — retry without phone, or return existing.
        existing = User.objects.filter(telegram_id=tg_id).first()
        if existing:
            return existing
        user.phone = None
        user.save()
    _start_student_free_trial(user)
    return user


def _start_student_free_trial(user: User) -> None:
    try:
        from billing.trial import ensure_signup_free_trial

        ensure_signup_free_trial(user)
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "signup free trial failed user=%s", getattr(user, "id", None)
        )


def issue_tokens(user: User, *, bump: bool = True) -> dict:
    from accounts.auth_session import bump_auth_epoch, stamp_token_epoch

    if bump:
        bump_auth_epoch(user)
    refresh = RefreshToken.for_user(user)
    stamp_token_epoch(refresh, user)
    access = refresh.access_token
    stamp_token_epoch(access, user)
    return {
        "access": str(access),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    }
