"""Critical #2 — group accepts a teacher only for their account subject."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from catalog.models import Subject
from groups.models import GroupTeacher, StudyGroup, TeacherSubjectRole

User = get_user_model()


class GroupTeacherSubjectMatchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.bio = Subject.objects.create(name="أحياء-gt", slug="bio-gt", theme_key="bio")
        self.math = Subject.objects.create(name="رياضيات-gt", slug="math-gt", theme_key="math")
        self.admin = User.objects.create_user(
            email="admin-gt@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="alaa-gt@test.com",
            password="pass12345",
            full_name="Alaa Bio",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        TeacherSubjectRole.objects.create(
            teacher=self.teacher,
            subject=self.bio,
            role=TeacherSubjectRole.Role.MAIN,
        )
        self.group = StudyGroup.objects.create(name="مجموعة اختبار-gt")
        self.client.force_authenticate(user=self.admin)

    def test_reject_teacher_for_other_subject(self):
        res = self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": self.teacher.id, "subject": self.math.id},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("غير مادته", str(res.data))
        self.assertFalse(
            GroupTeacher.objects.filter(group=self.group, teacher=self.teacher).exists()
        )
        self.assertFalse(
            TeacherSubjectRole.objects.filter(
                teacher=self.teacher, subject=self.math
            ).exists()
        )

    def test_accept_teacher_for_own_subject(self):
        res = self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": self.teacher.id, "subject": self.bio.id},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(
            GroupTeacher.objects.filter(
                group=self.group, teacher=self.teacher, subject=self.bio
            ).exists()
        )

    def test_defaults_subject_from_teacher_account(self):
        res = self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": self.teacher.id},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        link = GroupTeacher.objects.get(group=self.group, teacher=self.teacher)
        self.assertEqual(link.subject_id, self.bio.id)

    def test_reject_second_teacher_same_subject(self):
        other = User.objects.create_user(
            email="shimaa-gt@test.com",
            password="pass12345",
            full_name="Shimaa",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        TeacherSubjectRole.objects.create(
            teacher=other,
            subject=self.bio,
            role=TeacherSubjectRole.Role.SECONDARY,
        )
        self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": self.teacher.id, "subject": self.bio.id},
            format="json",
        )
        res = self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": other.id, "subject": self.bio.id},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(res.data.get("code"), "subject_teacher_exists")
        self.assertEqual(
            GroupTeacher.objects.filter(group=self.group, subject=self.bio).count(), 1
        )
        self.assertEqual(
            GroupTeacher.objects.get(group=self.group, subject=self.bio).teacher_id,
            self.teacher.id,
        )

    def test_replace_existing_teacher_for_subject(self):
        other = User.objects.create_user(
            email="ahmed-gt@test.com",
            password="pass12345",
            full_name="أحمد",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        TeacherSubjectRole.objects.create(
            teacher=other,
            subject=self.bio,
            role=TeacherSubjectRole.Role.SECONDARY,
        )
        self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {"teacher_id": self.teacher.id, "subject": self.bio.id},
            format="json",
        )
        res = self.client.post(
            f"/api/admin/groups/{self.group.id}/teachers/",
            {
                "teacher_id": other.id,
                "subject": self.bio.id,
                "replace_existing": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(
            GroupTeacher.objects.filter(group=self.group, subject=self.bio).count(), 1
        )
        self.assertEqual(
            GroupTeacher.objects.get(group=self.group, subject=self.bio).teacher_id,
            other.id,
        )
