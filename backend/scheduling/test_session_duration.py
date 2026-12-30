"""Class duration is 60, 90, or 120 minutes, set by admin or the class teacher."""

from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from catalog.models import Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup
from scheduling.models import Session, TeacherAvailability
from scheduling.weeks import saturday_of

User = get_user_model()
RIYADH = ZoneInfo("Asia/Riyadh")


class SessionDurationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.bio = Subject.objects.create(name="أحياء-مدة", slug="bio-dur", theme_key="bio")
        self.admin = User.objects.create_user(
            email="admin-dur@test.com",
            password="pass12345",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-dur@test.com",
            password="pass12345",
            full_name="مدرس",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        self.other = User.objects.create_user(
            email="t-other-dur@test.com",
            password="pass12345",
            full_name="مدرس آخر",
            role=User.Role.TEACHER,
            taught_subject=self.bio,
        )
        self.student = User.objects.create_user(
            email="s-dur@test.com",
            password="pass12345",
            full_name="طالب",
            role=User.Role.STUDENT,
        )
        self.group = StudyGroup.objects.create(name="مجموعة مدة")
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.bio
        )
        GroupStudent.objects.create(group=self.group, student=self.student)

    def _sunday_at(self, hour, minute=0):
        now = timezone.now().astimezone(RIYADH)
        days_ahead = (6 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 20:
            days_ahead = 7
        day = (now + timedelta(days=days_ahead)).date()
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=RIYADH)
        return local.astimezone(dt_timezone.utc)

    def _open(self, start, end_hour=20, end_minute=0):
        local = start.astimezone(RIYADH)
        TeacherAvailability.objects.get_or_create(
            teacher=self.teacher,
            week_start=saturday_of(local.date()),
            weekday=local.weekday(),
            start_time=time(16, 0),
            end_time=time(end_hour, end_minute),
        )

    def _create(self, duration, start=None):
        start = start or self._sunday_at(16)
        self._open(start)
        self.client.force_authenticate(user=self.admin)
        return self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.group.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": duration,
            },
            format="json",
        )

    def test_admin_can_create_sixty_ninety_and_two_hours(self):
        for duration, hour, minute in ((60, 16, 0), (90, 17, 0), (120, 18, 30)):
            start = self._sunday_at(hour, minute)
            self._open(start, end_hour=21)
            res = self._create(duration, start)
            self.assertEqual(res.status_code, 201, res.data)
            self.assertEqual(res.data["duration_minutes"], duration)

    def test_admin_cannot_create_other_durations(self):
        res = self._create(45)
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("مدة", str(res.data))
        self.assertEqual(Session.objects.count(), 0)

    def test_teacher_can_set_own_class_duration(self):
        created = self._create(60)
        self.assertEqual(created.status_code, 201, created.data)
        session_id = created.data["id"]

        self.client.force_authenticate(user=self.teacher)
        res = self.client.patch(
            f"/api/sessions/{session_id}/",
            {"duration_minutes": 90},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["duration_minutes"], 90)
        self.assertEqual(Session.objects.get(pk=session_id).duration_minutes, 90)

        day = Session.objects.get(pk=session_id).start_time.astimezone(RIYADH).date()
        listed = self.client.get(f"/api/teacher/classes/?date={day.isoformat()}")
        self.assertEqual(listed.status_code, 200)
        rows = listed.data.get("selected_sessions") or []
        match = next((r for r in rows if r["id"] == session_id), None)
        self.assertIsNotNone(match)
        self.assertEqual(match["duration_minutes"], 90)
        self.assertEqual(match["duration_label"], "ساعة ونصف")

    def test_teacher_cannot_set_duration_outside_availability(self):
        start = self._sunday_at(16)
        self._open(start, end_hour=17, end_minute=30)
        self.client.force_authenticate(user=self.admin)
        created = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة",
                "subject": self.bio.id,
                "group": self.group.id,
                "teacher": self.teacher.id,
                "start_time": start.isoformat(),
                "duration_minutes": 60,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)

        self.client.force_authenticate(user=self.teacher)
        res = self.client.patch(
            f"/api/sessions/{created.data['id']}/",
            {"duration_minutes": 120},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("متاح", str(res.data))
        self.assertEqual(
            Session.objects.get(pk=created.data["id"]).duration_minutes, 60
        )

    def test_other_teacher_and_student_cannot_set_duration(self):
        created = self._create(60)
        session_id = created.data["id"]

        self.client.force_authenticate(user=self.other)
        denied = self.client.patch(
            f"/api/sessions/{session_id}/",
            {"duration_minutes": 120},
            format="json",
        )
        self.assertIn(denied.status_code, (403, 404))

        self.client.force_authenticate(user=self.student)
        student = self.client.patch(
            f"/api/sessions/{session_id}/",
            {"duration_minutes": 120},
            format="json",
        )
        self.assertEqual(student.status_code, 403)
        self.assertEqual(Session.objects.get(pk=session_id).duration_minutes, 60)

    def test_teacher_cannot_change_start_time(self):
        created = self._create(60)
        session_id = created.data["id"]
        original = Session.objects.get(pk=session_id).start_time

        self.client.force_authenticate(user=self.teacher)
        res = self.client.patch(
            f"/api/sessions/{session_id}/",
            {
                "duration_minutes": 90,
                "start_time": (original + timedelta(hours=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        session = Session.objects.get(pk=session_id)
        self.assertEqual(session.duration_minutes, 90)
        self.assertEqual(session.start_time, original)

    def test_ended_class_duration_stays_locked(self):
        session = Session.objects.create(
            title="انتهت",
            subject=self.bio,
            group=self.group,
            teacher=self.teacher,
            start_time=timezone.now() - timedelta(hours=3),
            duration_minutes=60,
            status=Session.Status.DONE,
        )
        self.client.force_authenticate(user=self.teacher)
        res = self.client.patch(
            f"/api/sessions/{session.id}/",
            {"duration_minutes": 90},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(Session.objects.get(pk=session.id).duration_minutes, 60)

    def test_admin_can_update_duration(self):
        created = self._create(60)
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            f"/api/sessions/{created.data['id']}/",
            {"duration_minutes": 120},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["duration_minutes"], 120)
