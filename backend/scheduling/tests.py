from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Subscription
from catalog.models import Lesson, Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup
from scheduling.models import Session, SessionAttendance, sync_session_statuses


def _gold(user, days=30):
    return Subscription.objects.create(
        student=user,
        plan=Subscription.Plan.GOLD,
        start_date=timezone.now().date(),
        end_date=(timezone.now() + timedelta(days=days)).date(),
    )


class SessionStatusSyncTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(
            name="رياضيات-اختبار", slug="math-test-sync", order=1
        )
        self.admin = User.objects.create_user(
            email="admin-sync@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.group = StudyGroup.objects.create(name="G-sync", created_by=self.admin)

    def test_marks_ended_live_session_as_done(self):
        now = timezone.now()
        s = Session.objects.create(
            subject=self.subject,
            group=self.group,
            title="حصة منتهية",
            start_time=now - timedelta(hours=2),
            duration_minutes=60,
            status=Session.Status.LIVE,
        )
        sync_session_statuses()
        s.refresh_from_db()
        self.assertEqual(s.status, Session.Status.DONE)

    def test_marks_started_scheduled_as_live(self):
        now = timezone.now()
        s = Session.objects.create(
            subject=self.subject,
            group=self.group,
            title="حصة جارية",
            start_time=now - timedelta(minutes=10),
            duration_minutes=60,
            status=Session.Status.SCHEDULED,
        )
        sync_session_statuses()
        s.refresh_from_db()
        self.assertEqual(s.status, Session.Status.LIVE)

    def test_future_scheduled_not_touched(self):
        now = timezone.now()
        s = Session.objects.create(
            subject=self.subject,
            group=self.group,
            title="حصة قادمة",
            start_time=now + timedelta(days=1),
            duration_minutes=60,
            status=Session.Status.SCHEDULED,
        )
        sync_session_statuses()
        s.refresh_from_db()
        self.assertEqual(s.status, Session.Status.SCHEDULED)

    def test_list_sessions_auto_closes_stuck_live(self):
        now = timezone.now()
        Session.objects.create(
            subject=self.subject,
            group=self.group,
            title="عالقة",
            start_time=now - timedelta(hours=3),
            duration_minutes=45,
            status=Session.Status.LIVE,
        )
        student = User.objects.create_user(
            email="stu-sync@test.local",
            password="Passw0rd!",
            full_name="Student",
            role=User.Role.STUDENT,
        )
        _gold(student)
        GroupStudent.objects.create(group=self.group, student=student)
        client = APIClient()
        client.force_authenticate(user=student)
        res = client.get("/api/sessions/?when=upcoming")
        self.assertEqual(res.status_code, 200)
        # Ended session must not remain in upcoming.
        self.assertTrue(all(row["status"] != "live" for row in res.data))
        self.assertTrue(
            Session.objects.filter(title="عالقة", status=Session.Status.DONE).exists()
        )


class TeacherSessionScopeTests(TestCase):
    def setUp(self):
        self.math = Subject.objects.create(name="رياضيات-نطاق", slug="math-scope", order=1)
        self.phys = Subject.objects.create(name="فيزياء-نطاق", slug="phys-scope", order=2)
        self.admin = User.objects.create_user(
            email="admin-scope@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="teacher-scope@test.local",
            password="Passw0rd!",
            full_name="Teacher",
            role=User.Role.TEACHER,
            taught_subject=self.math,
        )
        self.g1 = StudyGroup.objects.create(name="G1", created_by=self.admin)
        self.g2 = StudyGroup.objects.create(name="G2", created_by=self.admin)
        GroupTeacher.objects.create(
            group=self.g1, teacher=self.teacher, subject=self.math
        )
        now = timezone.now()
        Session.objects.create(
            subject=self.math,
            group=self.g1,
            title="رياضيات لي",
            start_time=now + timedelta(hours=2),
            duration_minutes=60,
        )
        Session.objects.create(
            subject=self.phys,
            group=self.g1,
            title="فيزياء ليس لي",
            start_time=now + timedelta(hours=3),
            duration_minutes=60,
        )
        Session.objects.create(
            subject=self.math,
            group=self.g2,
            title="رياضيات مجموعة أخرى",
            start_time=now + timedelta(hours=4),
            duration_minutes=60,
        )

    def test_teacher_sees_only_own_subject_groups(self):
        client = APIClient()
        client.force_authenticate(user=self.teacher)
        res = client.get("/api/sessions/")
        self.assertEqual(res.status_code, 200)
        titles = {row["title"] for row in res.data}
        self.assertIn("رياضيات لي", titles)
        self.assertNotIn("فيزياء ليس لي", titles)
        self.assertNotIn("رياضيات مجموعة أخرى", titles)


class HeavyScheduleListTests(TestCase):
    def test_list_many_sessions_stays_fast(self):
        subject = Subject.objects.create(
            name="رياضيات-ثقيل", slug="math-heavy", order=1
        )
        admin = User.objects.create_user(
            email="admin-heavy@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        group = StudyGroup.objects.create(name="Heavy", created_by=admin)
        student = User.objects.create_user(
            email="stu-heavy@test.local",
            password="Passw0rd!",
            full_name="Student",
            role=User.Role.STUDENT,
        )
        _gold(student)
        GroupStudent.objects.create(group=group, student=student)
        now = timezone.now()
        Session.objects.bulk_create(
            [
                Session(
                    subject=subject,
                    group=group,
                    title=f"S{i}",
                    start_time=now + timedelta(hours=i),
                    duration_minutes=45,
                    status=Session.Status.SCHEDULED,
                )
                for i in range(1, 121)
            ]
        )
        # Sprinkle a few that need syncing
        Session.objects.bulk_create(
            [
                Session(
                    subject=subject,
                    group=group,
                    title=f"OLD{i}",
                    start_time=now - timedelta(hours=i + 2),
                    duration_minutes=30,
                    status=Session.Status.LIVE,
                )
                for i in range(20)
            ]
        )
        client = APIClient()
        client.force_authenticate(user=student)
        import time

        t0 = time.perf_counter()
        res = client.get("/api/sessions/?when=upcoming")
        elapsed = time.perf_counter() - t0
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 120)
        # Remote Neon latency varies; catch pathological regressions only.
        self.assertLess(elapsed, 12.0, f"schedule list too slow: {elapsed:.2f}s")


class BBBJoinTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(name="رياضيات-لايف", slug="math-bbb", order=1)
        self.admin = User.objects.create_user(
            email="admin-bbb@test.local",
            password="Passw0rd!",
            full_name="مدير",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="teacher-bbb@test.local",
            password="Passw0rd!",
            full_name="أستاذ",
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            email="student-bbb@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
        )
        self.outsider = User.objects.create_user(
            email="out-bbb@test.local",
            password="Passw0rd!",
            full_name="خارج",
            role=User.Role.STUDENT,
        )
        self.group = StudyGroup.objects.create(name="مجموعة أ", created_by=self.admin)
        GroupTeacher.objects.create(group=self.group, teacher=self.teacher, subject=self.subject)
        GroupStudent.objects.create(group=self.group, student=self.student)
        _gold(self.student)
        _gold(self.outsider)
        self.lesson = Lesson.objects.create(subject=self.subject, title="درس", order_number=1)
        self.client = APIClient()

    def test_admin_create_assigns_meeting_id(self):
        self.client.force_authenticate(user=self.admin)
        start = (timezone.now() + timedelta(hours=2)).isoformat()
        res = self.client.post(
            "/api/sessions/",
            {
                "title": "حصة لايف",
                "subject": self.subject.id,
                "group": self.group.id,
                "start_time": start,
                "duration_minutes": 60,
                "lesson": self.lesson.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data["bbb_meeting_id"].startswith("zad-session-"))
        self.assertEqual(res.data["teacher"], self.teacher.id)
        self.assertEqual(res.data["join_mode"], "bbb")

    def test_outsider_cannot_join(self):
        session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            start_time=timezone.now(),
            duration_minutes=60,
            bbb_meeting_id="zad-session-x",
        )
        self.client.force_authenticate(user=self.outsider)
        res = self.client.post(f"/api/sessions/{session.id}/join/")
        self.assertEqual(res.status_code, 404)

    def test_student_join_returns_personal_url(self):
        from unittest.mock import patch
        session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            start_time=timezone.now(),
            duration_minutes=60,
            bbb_meeting_id="zad-session-9",
            teacher_joined_zoom=True,
            status=Session.Status.LIVE,
        )
        self.client.force_authenticate(user=self.student)
        with patch("scheduling.views.bbb_configured", return_value=True), patch(
            "scheduling.views.join_url", return_value="https://bbb.example/join/student"
        ):
            res = self.client.post(f"/api/sessions/{session.id}/join/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["url"], "https://bbb.example/join/student")
        self.assertEqual(res.data["role"], "viewer")

    def test_teacher_join_is_moderator(self):
        from unittest.mock import patch
        session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            start_time=timezone.now(),
            duration_minutes=60,
        )
        self.client.force_authenticate(user=self.teacher)
        with patch("scheduling.views.bbb_configured", return_value=True), patch(
            "scheduling.views.join_url", return_value="https://bbb.example/join/teacher"
        ) as mocked:
            res = self.client.post(f"/api/sessions/{session.id}/join/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["role"], "moderator")
        self.assertTrue(mocked.call_args.kwargs["moderator"])
        session.refresh_from_db()
        self.assertTrue(session.teacher_joined_zoom)

    def test_join_url_is_opened_by_the_browser(self):
        import hashlib
        from unittest.mock import MagicMock, patch
        from urllib.parse import parse_qsl, urlencode, urlsplit

        from django.test import override_settings

        from scheduling.bbb import join_url

        session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            start_time=timezone.now(),
            duration_minutes=60,
        )
        xml = b"""<?xml version="1.0"?>
        <response><returncode>SUCCESS</returncode></response>"""
        mock_resp = MagicMock()
        mock_resp.read.return_value = xml
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        with override_settings(
            BBB_URL="https://bbb.example/bigbluebutton/demo",
            BBB_SECRET="test-secret",
            BBB_CHECKSUM="sha1",
            BBB_LOGOUT_URL="https://school.example/schedule",
            SECRET_KEY="unit-secret",
        ):
            with patch("scheduling.bbb.urllib.request.urlopen", return_value=mock_resp) as urlopen:
                url = join_url(session, full_name="طالب", user_id=5, moderator=False)

        self.assertEqual(urlopen.call_count, 1)
        called = urlopen.call_args[0][0].full_url
        self.assertIn("/api/create?", called)
        self.assertNotIn("/api/join?", called)
        create_params = dict(parse_qsl(urlsplit(called).query, keep_blank_values=True))
        self.assertEqual(
            create_params["logoutURL"],
            "https://school.example/schedule",
        )
        self.assertTrue(url.startswith("https://bbb.example/bigbluebutton/demo/api/join?"))
        parts = urlsplit(url)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        params = dict(pairs)
        self.assertEqual(params["role"], "VIEWER")
        self.assertEqual(params["redirect"], "true")
        self.assertEqual(params["fullName"], "طالب")
        self.assertEqual(params["logoutURL"], "https://school.example/schedule")
        self.assertEqual(params["userdata-bbb_force_listen_only"], "true")
        self.assertEqual(params["userdata-bbb_auto_join_audio"], "false")
        self.assertEqual(params["userdata-bbb_override_default_locale"], "ar")
        query = urlencode([(k, v) for k, v in pairs if k != "checksum"])
        expect = hashlib.sha1(f"join{query}test-secret".encode()).hexdigest()
        self.assertEqual(params["checksum"], expect)

        with override_settings(
            BBB_URL="https://bbb.example/bigbluebutton/demo",
            BBB_SECRET="test-secret",
            BBB_CHECKSUM="sha1",
            SECRET_KEY="unit-secret",
        ):
            with patch("scheduling.bbb.urllib.request.urlopen", return_value=mock_resp):
                teacher_url = join_url(
                    session, full_name="أستاذ", user_id=2, moderator=True
                )
        teacher_params = dict(parse_qsl(urlsplit(teacher_url).query, keep_blank_values=True))
        self.assertEqual(teacher_params["role"], "MODERATOR")
        self.assertNotIn("userdata-bbb_force_listen_only", teacher_params)
        self.assertEqual(teacher_params["userdata-bbb_auto_join_audio"], "false")
        self.assertEqual(teacher_params["userdata-bbb_listen_only_mode"], "true")


class ExtraSessionTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(
            name="رياضيات-إضافي", slug="math-extra", order=1
        )
        self.admin = User.objects.create_user(
            email="admin-extra@test.local",
            password="Passw0rd!",
            full_name="Admin",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-extra@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            email="s-extra@test.local",
            password="Passw0rd!",
            full_name="S",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=self.student,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.group = StudyGroup.objects.create(name="مجموعة إضافي", created_by=self.admin)
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.subject
        )
        GroupStudent.objects.create(group=self.group, student=self.student)
        self.client = APIClient()

    def test_extra_requires_title_override(self):
        self.client.force_authenticate(user=self.admin)
        start = (timezone.now() + timedelta(days=1)).isoformat()
        res = self.client.post(
            "/api/sessions/",
            {
                "session_type": "extra",
                "subject": self.subject.id,
                "group": self.group.id,
                "start_time": start,
                "duration_minutes": 60,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_admin_creates_extra_with_badge_fields(self):
        self.client.force_authenticate(user=self.admin)
        start = (timezone.now() + timedelta(days=2)).isoformat()
        res = self.client.post(
            "/api/sessions/",
            {
                "session_type": "extra",
                "title_override": "المثلثات — حصة إضافية",
                "subject": self.subject.id,
                "group": self.group.id,
                "start_time": start,
                "duration_minutes": 45,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["session_type"], "extra")
        self.assertTrue(res.data["is_extra"])
        self.assertEqual(res.data["display_title"], "المثلثات — حصة إضافية")
        self.assertIsNone(res.data.get("session_number"))

        self.client.force_authenticate(user=self.student)
        listed = self.client.get("/api/sessions/")
        self.assertEqual(listed.status_code, 200)
        rows = listed.data["results"] if isinstance(listed.data, dict) else listed.data
        match = next((r for r in rows if r["id"] == res.data["id"]), None)
        self.assertIsNotNone(match)
        self.assertTrue(match["is_extra"])


class StudentJoinGateTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(
            name="فيزياء-دخول", slug="physics-join", order=1
        )
        self.admin = User.objects.create_user(
            email="admin-join@test.local",
            password="Passw0rd!",
            full_name="A",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-join@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            email="s-join@test.local",
            password="Passw0rd!",
            full_name="S",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=self.student,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.group = StudyGroup.objects.create(name="مجموعة دخول", created_by=self.admin)
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.subject
        )
        GroupStudent.objects.create(group=self.group, student=self.student)
        self.session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            start_time=timezone.now() - timedelta(minutes=5),
            duration_minutes=60,
            zoom_link="https://zoom.example/j/1",
        )
        self.client = APIClient()

    def test_student_blocked_before_teacher(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(f"/api/sessions/{self.session.id}/join/")
        self.assertEqual(res.status_code, 403)

    def test_student_join_marks_present(self):
        self.session.teacher_joined_zoom = True
        self.session.save(update_fields=["teacher_joined_zoom"])
        self.client.force_authenticate(user=self.student)
        res = self.client.post(f"/api/sessions/{self.session.id}/join/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data.get("url"))
        row = SessionAttendance.objects.get(session=self.session, student=self.student)
        self.assertEqual(row.status, SessionAttendance.Status.PRESENT)
        self.assertEqual(row.status_source, SessionAttendance.StatusSource.AUTO)
        self.assertIsNotNone(row.joined_at)

    def test_teacher_blocked_more_than_10_minutes_early(self):
        """Critical #18: teacher join opens only 10 minutes before start."""
        future = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة لاحقة",
            start_time=timezone.now() + timedelta(hours=2),
            duration_minutes=60,
            zoom_link="https://zoom.example/j/2",
        )
        self.client.force_authenticate(user=self.teacher)
        res = self.client.post(f"/api/sessions/{future.id}/join/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("عشر", res.data.get("detail", ""))

    def test_list_exposes_can_join_and_hint_for_student(self):
        upcoming = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="قادمة",
            start_time=timezone.now() + timedelta(days=1),
            duration_minutes=60,
            zoom_link="https://zoom.example/j/3",
        )
        self.client.force_authenticate(user=self.student)
        res = self.client.get("/api/sessions/")
        self.assertEqual(res.status_code, 200)
        rows = res.data["results"] if isinstance(res.data, dict) else res.data
        row = next(r for r in rows if r["id"] == upcoming.id)
        self.assertFalse(row["can_join"])
        self.assertTrue(str(row["join_hint"]).startswith("تبدأ"))
