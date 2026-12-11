"""Critical #15 — students only see sessions for their own groups."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Subscription
from catalog.models import Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup, TeacherSubjectRole
from scheduling.models import Session


class StudentSessionScopeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.subject = Subject.objects.create(
            name="أحياء-نطاق", slug="bio-scope", order=1
        )
        self.admin = User.objects.create_user(
            email="a-scope@test.local",
            password="Passw0rd!",
            full_name="A",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-scope@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
            taught_subject=self.subject,
        )
        TeacherSubjectRole.objects.create(
            teacher=self.teacher,
            subject=self.subject,
            role=TeacherSubjectRole.Role.MAIN,
        )
        self.g_mine = StudyGroup.objects.create(name="مجموعتي")
        self.g_other = StudyGroup.objects.create(name="مجموعة 1")
        GroupTeacher.objects.create(
            group=self.g_mine, teacher=self.teacher, subject=self.subject
        )
        GroupTeacher.objects.create(
            group=self.g_other, teacher=self.teacher, subject=self.subject
        )

        self.student = User.objects.create_user(
            email="hager-scope@test.local",
            password="Passw0rd!",
            full_name="Hager",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=self.student,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        GroupStudent.objects.create(group=self.g_mine, student=self.student)

        start = timezone.now() + timedelta(hours=2)
        self.mine = Session.objects.create(
            title="حصتي",
            subject=self.subject,
            group=self.g_mine,
            teacher=self.teacher,
            start_time=start,
            duration_minutes=60,
        )
        self.other = Session.objects.create(
            title="حصة مجموعة 1",
            subject=self.subject,
            group=self.g_other,
            teacher=self.teacher,
            start_time=start + timedelta(hours=1),
            duration_minutes=60,
        )
        self.orphan = Session.objects.create(
            title="بدون مجموعة",
            subject=self.subject,
            group=None,
            teacher=self.teacher,
            start_time=start + timedelta(hours=2),
            duration_minutes=60,
        )

    def test_student_lists_only_own_group_sessions(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.get("/api/sessions/")
        self.assertEqual(res.status_code, 200, res.data)
        rows = res.data["results"] if isinstance(res.data, dict) else res.data
        ids = {row["id"] for row in rows}
        self.assertIn(self.mine.id, ids)
        self.assertNotIn(self.other.id, ids)
        self.assertNotIn(self.orphan.id, ids)

    def test_student_cannot_retrieve_other_group_session(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.get(f"/api/sessions/{self.other.id}/")
        self.assertEqual(res.status_code, 404)

    def test_student_without_group_sees_none(self):
        lonely = User.objects.create_user(
            email="lonely-scope@test.local",
            password="Passw0rd!",
            full_name="Lonely",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=lonely,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.client.force_authenticate(user=lonely)
        res = self.client.get("/api/sessions/")
        self.assertEqual(res.status_code, 200, res.data)
        rows = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertEqual(rows, [])
