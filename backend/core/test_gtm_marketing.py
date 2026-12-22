from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from core.models import MarketingConfig, normalize_gtm_container_id


class GoogleTagManagerConfigTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-gtm@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )

    def test_normalize_gtm_id(self):
        self.assertEqual(normalize_gtm_container_id("gtm-abc123"), "GTM-ABC123")
        self.assertEqual(normalize_gtm_container_id("ABC123"), "GTM-ABC123")
        self.assertEqual(normalize_gtm_container_id(""), "")
        with self.assertRaises(ValueError):
            normalize_gtm_container_id("not valid!")

    def test_public_site_tracking_uses_maram_container_by_default(self):
        res = self.client.get("/api/public/site-tracking/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["gtm_container_id"], "GTM-PW3P48M8")

    def test_admin_can_set_and_clear_gtm(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            "/api/admin/marketing-seats/",
            {"gtm_container_id": "gtm-maram1"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["gtm_container_id"], "GTM-MARAM1")

        public = self.client.get("/api/public/site-tracking/")
        self.assertEqual(public.data["gtm_container_id"], "GTM-MARAM1")

        cleared = self.client.patch(
            "/api/admin/marketing-seats/",
            {"gtm_container_id": ""},
            format="json",
        )
        self.assertEqual(cleared.status_code, 200, cleared.data)
        self.assertEqual(cleared.data["gtm_container_id"], "")
        self.assertEqual(MarketingConfig.load().gtm_container_id, "")

    def test_invalid_gtm_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            "/api/admin/marketing-seats/",
            {"gtm_container_id": "!!bad!!"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
