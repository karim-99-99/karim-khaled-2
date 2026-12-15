"""Free-week trial: only the first lesson per subject (videos + materials)."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.trial import activate_free_trial
from catalog.models import Lesson, Subject
from core.access import (
    lesson_is_free_preview,
    student_on_free_trial_preview,
    user_has_full_content_access,
)
from core.time_rules import is_lesson_unlocked, lesson_is_schedule_locked
from groups.models import GroupStudent, StudyGroup
from scheduling.models import Session


@override_settings(
    GOLD_INSTALLMENT_2_DUE="2027-03-01",
    GOLD_INSTALLMENT_3_DUE="2027-04-01",
    STRIPE_SECRET_KEY="",
)
class FreeTrialFirstLessonAccessTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-trial-lesson@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="student-trial-lesson@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
            is_active=True,
        )
        self.subject = Subject.objects.create(name="أحياء", slug="bio-trial", order=1)
        self.lesson1 = Lesson.objects.create(
            subject=self.subject,
            title="الدرس الأول",
            order_number=1,
            bunny_video_id="vid-first",
            pdf_url="https://example.com/first.pdf",
        )
        self.lesson2 = Lesson.objects.create(
            subject=self.subject,
            title="الدرس الثاني",
            order_number=2,
            bunny_video_id="vid-second",
            pdf_url="https://example.com/second.pdf",
        )
        self.group = StudyGroup.objects.create(name="G-trial-lesson")
        GroupStudent.objects.create(group=self.group, student=self.student)
        now = timezone.now()
        # Two foundation classes already started — would unlock lesson 2 for paid gold.
        for i, lesson in enumerate([self.lesson1, self.lesson2], start=0):
            Session.objects.create(
                group=self.group,
                subject=self.subject,
                teacher=self.admin,
                lesson=lesson,
                title=f"حصة {i + 1}",
                session_type=Session.SessionType.FOUNDATION,
                start_time=now - timedelta(days=2 - i),
                duration_minutes=60,
                status=Session.Status.DONE,
            )

    def test_trial_limits_to_first_lesson_even_if_schedule_would_open_more(self):
        activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        student = User.objects.get(pk=self.student.pk)

        self.assertTrue(student_on_free_trial_preview(student))
        self.assertTrue(student.has_active_subscription)
        self.assertFalse(user_has_full_content_access(student))
        self.assertTrue(lesson_is_free_preview(self.lesson1))
        self.assertFalse(lesson_is_free_preview(self.lesson2))

        self.assertTrue(is_lesson_unlocked(student, self.lesson1))
        self.assertFalse(is_lesson_unlocked(student, self.lesson2))
        self.assertFalse(lesson_is_schedule_locked(student, self.lesson1))
        self.assertFalse(lesson_is_schedule_locked(student, self.lesson2))

        self.client.force_authenticate(user=student)
        first = self.client.get(f"/api/lessons/{self.lesson1.id}/")
        self.assertEqual(first.status_code, 200, first.data)
        self.assertFalse(first.data["is_locked"])
        self.assertFalse(first.data["schedule_locked"])
        self.assertEqual(first.data["bunny_video_id"], "vid-first")
        self.assertEqual(first.data["pdf_url"], "https://example.com/first.pdf")

        second = self.client.get(f"/api/lessons/{self.lesson2.id}/")
        self.assertEqual(second.status_code, 200, second.data)
        self.assertTrue(second.data["is_locked"])
        self.assertEqual(second.data["bunny_video_id"], "")
        self.assertEqual(second.data["pdf_url"], "")

    def test_after_installment_1_paid_full_gold_unlocks_apply(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        profile.installment_1_paid_at = timezone.now()
        profile.save(update_fields=["installment_1_paid_at"])
        student = User.objects.get(pk=self.student.pk)

        self.assertFalse(student_on_free_trial_preview(student))
        self.assertTrue(user_has_full_content_access(student))
        self.assertTrue(is_lesson_unlocked(student, self.lesson2))
