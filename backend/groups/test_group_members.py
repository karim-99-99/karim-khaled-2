"""Critical #4 — remove/move members, rename/delete group."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from catalog.models import Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup, TeacherSubjectRole

User = get_user_model()


class GroupMembersManageTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.bio = Subject.objects.create(name="أحياء-gm", slug="bio-gm", theme_key="bio")
        self.admin = User.objects.create_user(
            email="admin-gm@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-gm@test.com",
            password="pass12345",
            full_name="مدرس",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        TeacherSubjectRole.objects.create(
            teacher=self.teacher,
            subject=self.bio,
            role=TeacherSubjectRole.Role.MAIN,
        )
        self.student = User.objects.create_user(
            email="s-gm@test.com",
            password="pass12345",
            full_name="طالب",
            role=User.Role.STUDENT,
        )
        self.g1 = StudyGroup.objects.create(name="مجموعة 1-gm")
        self.g2 = StudyGroup.objects.create(name="مجموعة 2-gm")
        self.client.force_authenticate(user=self.admin)

    def test_remove_student_and_teacher(self):
        GroupStudent.objects.create(group=self.g1, student=self.student)
        link = GroupTeacher.objects.create(
            group=self.g1, teacher=self.teacher, subject=self.bio
        )
        res = self.client.delete(
            f"/api/admin/groups/{self.g1.id}/students/{self.student.id}/"
        )
        self.assertEqual(res.status_code, 204)
        self.assertFalse(
            GroupStudent.objects.filter(group=self.g1, student=self.student).exists()
        )
        res = self.client.delete(f"/api/admin/groups/{self.g1.id}/teachers/{link.id}/")
        self.assertEqual(res.status_code, 204)
        self.assertFalse(GroupTeacher.objects.filter(id=link.id).exists())

    def test_move_student_between_groups(self):
        GroupStudent.objects.create(group=self.g1, student=self.student)
        res = self.client.post(
            f"/api/admin/groups/{self.g1.id}/students/{self.student.id}/move/",
            {"target_group_id": self.g2.id},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertFalse(
            GroupStudent.objects.filter(group=self.g1, student=self.student).exists()
        )
        self.assertTrue(
            GroupStudent.objects.filter(group=self.g2, student=self.student).exists()
        )

    def test_rename_and_delete_group(self):
        res = self.client.patch(
            f"/api/admin/groups/{self.g1.id}/",
            {"name": "مجموعة محدثة"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.g1.refresh_from_db()
        self.assertEqual(self.g1.name, "مجموعة محدثة")
        res = self.client.delete(f"/api/admin/groups/{self.g1.id}/")
        self.assertEqual(res.status_code, 204)
        self.assertFalse(StudyGroup.objects.filter(id=self.g1.id).exists())
