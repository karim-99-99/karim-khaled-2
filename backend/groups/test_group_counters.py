"""Medium #20 — group counters: active / expired / unsubscribed (never subscribed)."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from billing.models import Subscription
from groups.models import GroupStudent, StudyGroup

User = get_user_model()


class GroupCounterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-g20@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.client.force_authenticate(user=self.admin)
        self.group = StudyGroup.objects.create(name="مجموعة عدادات-g20")

        self.active = User.objects.create_user(
            email="active-g20@test.com",
            password="pass12345",
            full_name="نشط",
            role=User.Role.STUDENT,
        )
        self.expired = User.objects.create_user(
            email="expired-g20@test.com",
            password="pass12345",
            full_name="منتهي",
            role=User.Role.STUDENT,
        )
        self.never = User.objects.create_user(
            email="never-g20@test.com",
            password="pass12345",
            full_name="بدون اشتراك",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=self.active,
            plan=Subscription.Plan.GOLD,
            start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=25),
        )
        Subscription.objects.create(
            student=self.expired,
            plan=Subscription.Plan.GOLD,
            start_date=today - timedelta(days=40),
            end_date=today - timedelta(days=1),
        )
        for stu in (self.active, self.expired, self.never):
            GroupStudent.objects.create(group=self.group, student=stu)

    def test_group_list_splits_expired_and_unsubscribed(self):
        res = self.client.get("/api/admin/groups/")
        self.assertEqual(res.status_code, 200)
        rows = res.data["results"] if isinstance(res.data, dict) else res.data
        row = next(r for r in rows if r["id"] == self.group.id)
        self.assertEqual(row["student_count"], 3)
        self.assertEqual(row["active_count"], 1)
        self.assertEqual(row["expired_count"], 1)
        self.assertEqual(row["unsubscribed_count"], 1)

    def test_member_subscription_status_labels(self):
        res = self.client.get(f"/api/admin/groups/{self.group.id}/students/")
        self.assertEqual(res.status_code, 200)
        by_id = {r["student_id"]: r["subscription_status"] for r in res.data}
        self.assertEqual(by_id[self.active.id], "active")
        self.assertEqual(by_id[self.expired.id], "expired")
        self.assertEqual(by_id[self.never.id], "none")
