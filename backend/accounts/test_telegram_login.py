"""Telegram OIDC login — popup double-complete must keep the first JWT valid."""

import base64
import hashlib
import hmac
import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import TelegramOAuthState, User
from accounts.telegram_oidc import (
    complete_telegram_login,
    complete_telegram_widget,
    start_telegram_oauth,
    upsert_telegram_user_from_claims,
    verify_telegram_widget,
)

TG_SETTINGS = dict(
    TELEGRAM_CLIENT_ID="123456789",
    TELEGRAM_CLIENT_SECRET="web-login-secret",
    TELEGRAM_BOT_TOKEN="123456789:AA-test-bot-token",
    TELEGRAM_ALLOWED_REDIRECT_URIS=[
        "http://localhost:5173/auth/telegram/callback",
        "https://maramedu.com/auth/telegram/callback",
    ],
    CORS_ALLOWED_ORIGINS=["http://localhost:5173", "https://maramedu.com"],
)


def _widget_payload(*, user_id=42, first_name="Karim", username="karim"):
    auth_date = int(timezone.now().timestamp())
    fields = {
        "id": str(user_id),
        "first_name": first_name,
        "username": username,
        "auth_date": str(auth_date),
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hashlib.sha256(TG_SETTINGS["TELEGRAM_BOT_TOKEN"].encode()).digest()
    fields["hash"] = hmac.new(
        secret, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    fields["id"] = user_id
    fields["auth_date"] = auth_date
    return fields


@override_settings(**TG_SETTINGS)
class TelegramStartTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_start_includes_oidc_pkce_without_widget_params(self):
        data = start_telegram_oauth("http://localhost:5173/auth/telegram/callback")
        self.assertTrue(data["success"])
        parsed = urlparse(data["url"])
        self.assertEqual(parsed.netloc, "oauth.telegram.org")
        qs = parse_qs(parsed.query)
        self.assertNotIn("origin", qs)
        self.assertNotIn("bot_id", qs)
        self.assertEqual(qs["client_id"], ["123456789"])
        self.assertEqual(qs["redirect_uri"], ["http://localhost:5173/auth/telegram/callback"])
        self.assertEqual(qs["code_challenge_method"], ["S256"])
        self.assertTrue(qs["code_challenge"][0])
        self.assertTrue(TelegramOAuthState.objects.filter(state=data["state"]).exists())

    def test_start_purges_expired_oauth_states(self):
        TelegramOAuthState.objects.create(
            state="expired-state",
            code_verifier="verifier",
            redirect_uri="http://localhost:5173/auth/telegram/callback",
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        start_telegram_oauth("http://localhost:5173/auth/telegram/callback")
        self.assertFalse(
            TelegramOAuthState.objects.filter(state="expired-state").exists()
        )

    def test_start_rejects_unknown_redirect(self):
        with self.assertRaises(ValueError) as ctx:
            start_telegram_oauth("https://evil.example/callback")
        self.assertEqual(str(ctx.exception), "INVALID_REDIRECT_URI")

    @patch("accounts.telegram_oidc._preflight_telegram_auth_url")
    def test_start_endpoint(self, _preflight):
        res = self.client.post(
            "/api/auth/telegram/start/",
            {"redirect_uri": "https://maramedu.com/auth/telegram/callback"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data["url"].startswith("https://oauth.telegram.org/auth?"))
        _preflight.assert_called_once()

    @patch("accounts.telegram_oidc._preflight_telegram_auth_url")
    def test_begin_redirects_to_telegram(self, _preflight):
        res = self.client.get(
            "/api/auth/telegram/begin/",
            {"redirect_uri": "https://maramedu.com/auth/telegram/callback"},
        )
        self.assertEqual(res.status_code, 302, res.content)
        self.assertTrue(res["Location"].startswith("https://oauth.telegram.org/auth?"))

    def test_begin_rejects_unknown_redirect_without_open_redirect(self):
        res = self.client.get(
            "/api/auth/telegram/begin/",
            {"redirect_uri": "https://evil.example/auth/telegram/callback"},
        )
        self.assertEqual(res.status_code, 302, res.content)
        self.assertIn("/login?", res["Location"])
        self.assertIn("telegram_error=", res["Location"])
        self.assertNotIn("evil.example", res["Location"])

    @patch("accounts.telegram_oidc._preflight_telegram_auth_url")
    def test_start_endpoint_surfaces_unregistered_redirect(self, preflight):
        preflight.side_effect = ValueError("REDIRECT_URI_NOT_REGISTERED")
        res = self.client.post(
            "/api/auth/telegram/start/",
            {"redirect_uri": "https://maramedu.com/auth/telegram/callback"},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("BotFather", res.data["error"])


@override_settings(**TG_SETTINGS)
class TelegramCompleteIdempotentTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _start_state(self):
        data = start_telegram_oauth("http://localhost:5173/auth/telegram/callback")
        return data["state"]

    def _fake_exchange(self, *, code, state):
        row = TelegramOAuthState.objects.get(state=state)
        return {
            "sub": "111222",
            "id": 111222,
            "name": "طالب تيليجرام",
            "preferred_username": "tg_student",
            "phone_number": "966500111222",
            "_oauth_state_id": row.pk,
        }

    def test_second_complete_does_not_invalidate_first_tokens(self):
        """Regression: popup + opener both called complete and auth_epoch bumped twice."""
        state = self._start_state()
        with patch(
            "accounts.telegram_oidc.exchange_telegram_code",
            side_effect=self._fake_exchange,
        ):
            first = complete_telegram_login(code="oidc-code", state=state)
            second = complete_telegram_login(code="oidc-code", state=state)

        self.assertEqual(first["user"]["telegram_id"], "111222")
        self.assertEqual(second["user"]["id"], first["user"]["id"])

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {first['access']}")
        me_first = self.client.get("/api/auth/me/")
        self.assertEqual(me_first.status_code, 200, me_first.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {second['access']}")
        me_second = self.client.get("/api/auth/me/")
        self.assertEqual(me_second.status_code, 200, me_second.data)

        user = User.objects.get(telegram_id="111222")
        self.assertEqual(user.auth_epoch, 1)

    def test_complete_api_idempotent(self):
        state = self._start_state()
        with patch(
            "accounts.telegram_oidc.exchange_telegram_code",
            side_effect=self._fake_exchange,
        ):
            first = self.client.post(
                "/api/auth/telegram/complete/",
                {"code": "oidc-code", "state": state},
                format="json",
            )
            second = self.client.post(
                "/api/auth/telegram/complete/",
                {"code": "oidc-code", "state": state},
                format="json",
            )
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {first.data['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)


@override_settings(**TG_SETTINGS)
class TelegramAccountLinkTests(TestCase):
    def test_links_existing_student_by_verified_phone(self):
        existing = User.objects.create_user(
            email="student@example.com",
            password="Passw0rd!",
            full_name="طالب قديم",
            phone="+966500111222",
            role=User.Role.STUDENT,
        )
        user = upsert_telegram_user_from_claims(
            {
                "sub": "999",
                "id": 999,
                "name": "طالب تيليجرام",
                "phone_number": "966500111222",
            }
        )
        self.assertEqual(user.pk, existing.pk)
        existing.refresh_from_db()
        self.assertEqual(existing.telegram_id, "999")
        self.assertEqual(User.objects.filter(email__startswith="tg_").count(), 0)


@override_settings(**TG_SETTINGS)
class TelegramWidgetFallbackTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_widget_hash_roundtrip(self):
        payload = _widget_payload()
        verify_telegram_widget(payload)

    def test_widget_rejects_bad_hash(self):
        payload = _widget_payload()
        payload["hash"] = "0" * 64
        with self.assertRaises(ValueError) as ctx:
            verify_telegram_widget(payload)
        self.assertEqual(str(ctx.exception), "INVALID_WIDGET_HASH")

    def test_widget_complete_issues_tokens(self):
        payload = _widget_payload(user_id=77, first_name="نورة")
        first = complete_telegram_widget(widget=payload)
        self.assertIn("access", first)
        user = User.objects.get(telegram_id="77")
        self.assertIn("نورة", user.full_name)

        raw = base64.urlsafe_b64encode(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
        ).decode("ascii")
        res = self.client.post(
            "/api/auth/telegram/complete/",
            {"tg_auth_result": raw},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        # Same widget payload is a replay — first JWT must stay valid.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {first['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.auth_epoch, 1)

    def test_widget_expired(self):
        payload = _widget_payload()
        payload["auth_date"] = int((timezone.now() - timedelta(days=3)).timestamp())
        data_check_string = "\n".join(
            f"{k}={'' if v is None else v}"
            for k, v in sorted(payload.items())
            if k != "hash"
        )
        secret = hashlib.sha256(TG_SETTINGS["TELEGRAM_BOT_TOKEN"].encode()).digest()
        payload["hash"] = hmac.new(
            secret, data_check_string.encode(), hashlib.sha256
        ).hexdigest()
        with self.assertRaises(ValueError) as ctx:
            verify_telegram_widget(payload)
        self.assertEqual(str(ctx.exception), "WIDGET_EXPIRED")
