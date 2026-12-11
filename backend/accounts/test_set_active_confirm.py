"""Medium #21 — deactivating an account requires explicit platform-wide confirm."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()


class SetActiveConfirmTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-a21@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="stu-a21@test.com",
            password="pass12345",
            full_name="طالب",
            role=User.Role.STUDENT,
        )
        self.client.force_authenticate(user=self.admin)

    def test_deactivate_without_confirm_rejected(self):
        res = self.client.patch(
            f"/api/admin/users/{self.student.id}/set-active/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertTrue(res.data.get("requires_confirm"))
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_active)

    def test_deactivate_with_confirm_ok(self):
        res = self.client.patch(
            f"/api/admin/users/{self.student.id}/set-active/",
            {"is_active": False, "confirm_platform_deactivate": True},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_active)

    def test_reactivate_without_confirm_ok(self):
        self.student.is_active = False
        self.student.save(update_fields=["is_active"])
        res = self.client.patch(
            f"/api/admin/users/{self.student.id}/set-active/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_active)
