"""Medium #19 — reject duplicate study group names."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from groups.models import StudyGroup

User = get_user_model()


class UniqueGroupNameTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-g19@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.client.force_authenticate(user=self.admin)
        StudyGroup.objects.create(name="الصف الثالث - أ")

    def test_create_duplicate_rejected(self):
        res = self.client.post(
            "/api/admin/groups/",
            {"name": "الصف الثالث - أ"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("بهذا الاسم", str(res.data.get("name", res.data)))

    def test_create_duplicate_case_insensitive(self):
        StudyGroup.objects.create(name="Alpha Group")
        res = self.client.post(
            "/api/admin/groups/",
            {"name": "alpha group"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_rename_to_existing_rejected(self):
        other = StudyGroup.objects.create(name="مجموعة ب")
        res = self.client.patch(
            f"/api/admin/groups/{other.id}/",
            {"name": "الصف الثالث - أ"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_create_unique_ok(self):
        res = self.client.post(
            "/api/admin/groups/",
            {"name": "مجموعة جديدة"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["name"], "مجموعة جديدة")
