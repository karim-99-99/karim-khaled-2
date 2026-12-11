"""Critical #12 — admin warning for Gold subscribers without a group."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Subscription
from groups.models import GroupStudent, StudyGroup


class GoldWithoutGroupAdminTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="a-gold-group@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        today = timezone.now().date()
        self.gold_alone = User.objects.create_user(
            email="gold-alone@test.local",
            password="Passw0rd!",
            full_name="ذهبي بلا مجموعة",
            role=User.Role.STUDENT,
        )
        Subscription.objects.create(
            student=self.gold_alone,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.gold_in_group = User.objects.create_user(
            email="gold-group@test.local",
            password="Passw0rd!",
            full_name="ذهبي في مجموعة",
            role=User.Role.STUDENT,
        )
        Subscription.objects.create(
            student=self.gold_in_group,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        group = StudyGroup.objects.create(name="G-gold-warn")
        GroupStudent.objects.create(group=group, student=self.gold_in_group)

        self.silver_alone = User.objects.create_user(
            email="silver-alone@test.local",
            password="Passw0rd!",
            full_name="فضي بلا مجموعة",
            role=User.Role.STUDENT,
        )
        Subscription.objects.create(
            student=self.silver_alone,
            plan=Subscription.Plan.SILVER,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.client.force_authenticate(user=self.admin)

    def test_admin_accounts_lists_gold_without_group(self):
        res = self.client.get("/api/admin/accounts/")
        self.assertEqual(res.status_code, 200, res.data)
        rows = res.data.get("gold_without_group") or []
        ids = {r["id"] for r in rows}
        self.assertIn(self.gold_alone.id, ids)
        self.assertNotIn(self.gold_in_group.id, ids)
        self.assertNotIn(self.silver_alone.id, ids)
