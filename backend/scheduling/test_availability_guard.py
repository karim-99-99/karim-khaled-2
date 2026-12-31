"""Task 29 — admin cannot schedule outside teacher availability."""

from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from catalog.models import Lesson, Subject
from groups.models import GroupTeacher, StudyGroup
from scheduling.models import AdminClosedWindow, TeacherAvailability
from scheduling.weeks import saturday_of

User = get_user_model()
RIYADH = ZoneInfo("Asia/Riyadh")


class AvailabilityGuardTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.bio = Subject.objects.create(name="أحياء-29", slug="bio-29", theme_key="bio")
        self.admin = User.objects.create_user(
            email="admin29@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t29@test.com",
            password="pass12345",
            full_name="محمد",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        self.g = StudyGroup.objects.create(name="مجموعة ب")
        GroupTeacher.objects.create(
            group=self.g, teacher=self.teacher, subject=self.bio
        )
        self.lesson = Lesson.objects.create(subject=self.bio, title="درس", order_number=1)

    def _sunday_at(self, hour, minute=0):
        # Next Sunday at hour:minute Asia/Riyadh
        now = timezone.now().astimezone(RIYADH)
        days_ahead = (6 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 20:
            days_ahead = 7
        day = (now + timedelta(days=days_ahead)).date()
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=RIYADH)
        return local.astimezone(dt_timezone.utc)

    def test_reject_when_no_availability(self):
        self.client.force_authenticate(user=self.admin)
        start = self._sunday_at(16)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 120,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("مواعيد", str(res.data))

    def _slot(self, start):
        local = start.astimezone(RIYADH)
        return TeacherAvailability.objects.create(
            teacher=self.teacher,
            week_start=saturday_of(local.date()),
            weekday=local.weekday(),
            start_time=time(16, 0),
            end_time=time(20, 0),
        )

    def test_reject_outside_window(self):
        start = self._sunday_at(14)
        self._slot(start)
        self.client.force_authenticate(user=self.admin)
        # Sunday 14:00 Riyadh — outside 16–20
        start = self._sunday_at(14)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 120,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("غير متاح", str(res.data))

    def test_accept_inside_window(self):
        start = self._sunday_at(16)
        self._slot(start)
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 120,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)

    def test_other_week_does_not_open_this_week(self):
        start = self._sunday_at(16)
        slot = self._slot(start)
        slot.week_start = slot.week_start - timedelta(days=7)
        slot.save(update_fields=["week_start"])
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 120,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("هذا الأسبوع", str(res.data))

    def test_admin_closed_window_blocks_the_class(self):
        start = self._sunday_at(16)
        slot = self._slot(start)
        local = start.astimezone(RIYADH)
        AdminClosedWindow.objects.create(
            teacher=self.teacher,
            week_start=slot.week_start,
            weekday=local.weekday(),
            start_time=time(16, 0),
            end_time=time(18, 0),
        )
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 120,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("مغلق", str(res.data))

    def test_edit_title_without_availability_this_week(self):
        """Critical #5: renaming/status must work even if teacher has no windows now."""
        from scheduling.models import Session

        start = self._sunday_at(16)
        self._slot(start)
        self.client.force_authenticate(user=self.admin)
        create = self.client.post(
            "/api/sessions/",
            {
                "title": "مقدمة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 60,
                "lesson": self.lesson.id,
                "status": "scheduled",
            },
            format="json",
        )
        self.assertEqual(create.status_code, 201, create.data)
        session_id = create.data["id"]
        # Wipe this week's availability (old class still exists).
        TeacherAvailability.objects.filter(teacher=self.teacher).delete()
        res = self.client.patch(
            f"/api/sessions/{session_id}/",
            {"title": "مقدمة — محدّث", "status": "done"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        session = Session.objects.get(id=session_id)
        self.assertEqual(session.title, "مقدمة — محدّث")
        self.assertEqual(session.status, "done")

    def test_edit_time_still_requires_availability(self):
        start = self._sunday_at(16)
        self._slot(start)
        self.client.force_authenticate(user=self.admin)
        create = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.g.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 60,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(create.status_code, 201, create.data)
        TeacherAvailability.objects.filter(teacher=self.teacher).delete()
        res = self.client.patch(
            f"/api/sessions/{create.data['id']}/",
            {"start_time": self._sunday_at(18).isoformat()},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("مواعيد", str(res.data))
