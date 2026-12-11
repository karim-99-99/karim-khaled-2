"""Required #11 — admin manual lesson unlock for a gold student."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from billing.models import Subscription
from catalog.models import Lesson, LessonManualUnlock, Subject
from core.time_rules import is_lesson_unlocked
from groups.models import GroupStudent, StudyGroup

User = get_user_model()


class ManualLessonUnlockTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-unlock@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
        )
        self.subject = Subject.objects.create(name="أحياء", slug="bio-u", theme_key="bio")
        self.lesson = Lesson.objects.create(
            subject=self.subject, title="درس مقفل", order_number=5
        )
        self.student = User.objects.create_user(
            email="gold-unlock@test.local",
            password="Passw0rd!",
            full_name="طالب ذهبي",
            role=User.Role.STUDENT,
        )
        group = StudyGroup.objects.create(name="G-unlock")
        GroupStudent.objects.create(group=group, student=self.student)
        Subscription.objects.create(
            student=self.student,
            plan=Subscription.Plan.GOLD,
            start_date=timezone.now().date() - timedelta(days=1),
            end_date=timezone.now().date() + timedelta(days=30),
        )

    def test_locked_until_manual_unlock(self):
        self.assertFalse(is_lesson_unlocked(self.student, self.lesson))
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            "/api/admin/lesson-unlocks/",
            {"student_id": self.student.id, "lesson_id": self.lesson.id},
            format="json",
        )
        self.assertIn(res.status_code, (200, 201), res.data)
        self.assertTrue(
            LessonManualUnlock.objects.filter(
                student=self.student, lesson=self.lesson
            ).exists()
        )
        self.assertTrue(is_lesson_unlocked(self.student, self.lesson))
