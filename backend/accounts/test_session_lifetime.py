"""Critical #13 — JWT session lifetime (~30 days refresh)."""

from datetime import timedelta

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.settings import api_settings as jwt_api_settings

from accounts.models import User


class SessionLifetimeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="session-life@test.local",
            password="Passw0rd!",
            full_name="Session",
            role=User.Role.STUDENT,
        )

    def test_simplejwt_lifetimes_configured(self):
        access = settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]
        refresh = settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]
        # Refresh must cover multi-day device sessions (report #13 ≈ 30d).
        self.assertGreaterEqual(refresh, timedelta(days=7))
        self.assertGreaterEqual(access, timedelta(minutes=60))
        self.assertTrue(settings.SIMPLE_JWT.get("ROTATE_REFRESH_TOKENS"))

    def test_login_accepts_uppercase_email(self):
        login = self.client.post(
            "/api/auth/login/",
            {"email": "Session-Life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertEqual(login.data["user"]["email"], "session-life@test.local")

    def test_login_refresh_roundtrip(self):
        login = self.client.post(
            "/api/auth/login/",
            {"email": "session-life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertIn("access", login.data)
        self.assertIn("refresh", login.data)

        refreshed = self.client.post(
            "/api/auth/refresh/",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.data)
        self.assertIn("access", refreshed.data)
        # Rotation enabled → new refresh issued for continued device session.
        if jwt_api_settings.ROTATE_REFRESH_TOKENS:
            self.assertIn("refresh", refreshed.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refreshed.data['access']}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200, me.data)
        self.assertEqual(me.data.get("email"), "session-life@test.local")

    def test_second_login_invalidates_prior_access(self):
        """Required #8: one active session — new login bumps auth_epoch."""
        first = self.client.post(
            "/api/auth/login/",
            {"email": "session-life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        old_access = first.data["access"]

        second = self.client.post(
            "/api/auth/login/",
            {"email": "session-life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        me_old = self.client.get("/api/auth/me/")
        self.assertEqual(me_old.status_code, 401, me_old.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {second.data['access']}")
        me_new = self.client.get("/api/auth/me/")
        self.assertEqual(me_new.status_code, 200, me_new.data)

    def test_second_login_invalidates_prior_refresh(self):
        """Old refresh must not mint a new access token after another login."""
        first = self.client.post(
            "/api/auth/login/",
            {"email": "session-life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)

        second = self.client.post(
            "/api/auth/login/",
            {"email": "session-life@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)

        stale = self.client.post(
            "/api/auth/refresh/",
            {"refresh": first.data["refresh"]},
            format="json",
        )
        self.assertEqual(stale.status_code, 401, stale.data)

        current = self.client.post(
            "/api/auth/refresh/",
            {"refresh": second.data["refresh"]},
            format="json",
        )
        self.assertEqual(current.status_code, 200, current.data)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {current.data['access']}"
        )
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200, me.data)
