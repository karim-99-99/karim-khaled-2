"""Critical #1 — reject overlapping classes for the same teacher."""

from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from catalog.models import Lesson, Subject
from groups.models import GroupTeacher, StudyGroup
from scheduling.models import Session, TeacherAvailability
from scheduling.weeks import saturday_of

User = get_user_model()
RIYADH = ZoneInfo("Asia/Riyadh")


class SessionOverlapTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.bio = Subject.objects.create(name="أحياء-overlap", slug="bio-ov", theme_key="bio")
        self.chem = Subject.objects.create(name="كيمياء-overlap", slug="chem-ov", theme_key="chem")
        self.admin = User.objects.create_user(
            email="admin-ov@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-ov@test.com",
            password="pass12345",
            full_name="مدرس",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        self.g1 = StudyGroup.objects.create(name="مجموعة أ-ov")
        self.g2 = StudyGroup.objects.create(name="مجموعة ب-ov")
        GroupTeacher.objects.create(group=self.g1, teacher=self.teacher, subject=self.bio)
        GroupTeacher.objects.create(group=self.g2, teacher=self.teacher, subject=self.chem)
        self.bio_lesson = Lesson.objects.create(subject=self.bio, title="درس أحياء", order_number=1)
        self.chem_lesson = Lesson.objects.create(subject=self.chem, title="درس كيمياء", order_number=1)
        self.client.force_authenticate(user=self.admin)

    def _at(self, hour, minute=0):
        now = timezone.now().astimezone(RIYADH)
        days_ahead = (6 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 20:
            days_ahead = 7
        day = (now + timedelta(days=days_ahead)).date()
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=RIYADH)
        return local.astimezone(dt_timezone.utc)

    def _open_availability(self, start):
        local = start.astimezone(RIYADH)
        TeacherAvailability.objects.get_or_create(
            teacher=self.teacher,
            week_start=saturday_of(local.date()),
            weekday=local.weekday(),
            start_time=time(16, 0),
            end_time=time(23, 0),
        )

    def _create(self, *, group, subject, start, duration=60, expect_status=201):
        self._open_availability(start)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "group": group.id,
                "subject": subject.id,
                "start_time": start.isoformat(),
                "duration_minutes": duration,
                "lesson": self.bio_lesson.id if subject.id == self.bio.id else self.chem_lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, expect_status, res.data)
        return res

    def test_rejects_same_teacher_overlap_without_teacher_in_payload(self):
        start = self._at(16)
        self._create(group=self.g1, subject=self.bio, start=start, duration=60)
        # Overlapping 16:30–17:30 same teacher, other group/subject — no teacher field.
        res = self._create(
            group=self.g2,
            subject=self.chem,
            start=self._at(16, 30),
            duration=60,
            expect_status=400,
        )
        self.assertIn("مع", str(res.data))
        self.assertIn("مجموعة أ-ov", str(res.data))
        self.assertEqual(Session.objects.filter(teacher=self.teacher).count(), 1)

    def test_rejects_long_session_covering_later_slot(self):
        start = self._at(16)
        self._create(group=self.g1, subject=self.bio, start=start, duration=180)
        res = self._create(
            group=self.g2,
            subject=self.chem,
            start=self._at(18),
            duration=60,
            expect_status=400,
        )
        self.assertIn("مع", str(res.data))

    def test_confirm_overlap_cannot_bypass_teacher_conflict(self):
        start = self._at(16)
        self._create(group=self.g1, subject=self.bio, start=start, duration=60)
        self._open_availability(start)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "group": self.g2.id,
                "subject": self.chem.id,
                "start_time": self._at(16, 30).isoformat(),
                "duration_minutes": 60,
                "lesson": self.chem_lesson.id,
                "confirm_overlap": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(Session.objects.filter(teacher=self.teacher).count(), 1)

    def test_allows_non_overlapping_back_to_back(self):
        start = self._at(16)
        self._create(group=self.g1, subject=self.bio, start=start, duration=60)
        self._create(
            group=self.g2,
            subject=self.chem,
            start=self._at(17),
            duration=60,
            expect_status=201,
        )
        self.assertEqual(Session.objects.filter(teacher=self.teacher).count(), 2)
