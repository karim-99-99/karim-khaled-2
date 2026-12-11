"""Critical #7 — teacher-test publish window validation."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from assessments.models import CollectionQuestion
from catalog.models import Lesson, Subject
from groups.models import GroupTeacher, StudyGroup

RIYADH = ZoneInfo("Asia/Riyadh")


class TeacherTestWindowValidationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.subject = Subject.objects.create(
            name="أحياء-نافذة", slug="bio-window", order=1
        )
        self.teacher = User.objects.create_user(
            email="t-window@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
            taught_subject=self.subject,
        )
        self.group = StudyGroup.objects.create(name="G-window")
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.subject
        )
        self.lesson = Lesson.objects.create(
            subject=self.subject,
            title="درس نافذة",
            order_number=1,
            created_by=self.teacher,
        )
        self.qs = []
        for i in range(3):
            self.qs.append(
                CollectionQuestion.objects.create(
                    subject=self.subject,
                    lesson=self.lesson,
                    created_by=self.teacher,
                    text=f"س{i}",
                    options=[
                        {"key": "أ", "text": "1"},
                        {"key": "ب", "text": "2"},
                    ],
                    correct_answer="أ",
                    difficulty="easy",
                    needs_review=False,
                )
            )
        self.client.force_authenticate(user=self.teacher)

    def _payload(self, **overrides):
        now = timezone.now().astimezone(RIYADH)
        day = (now + timedelta(days=1)).date()
        opens = datetime(
            day.year, day.month, day.day, 16, 0, tzinfo=RIYADH
        )
        closes = datetime(
            day.year, day.month, day.day, 22, 0, tzinfo=RIYADH
        )
        data = {
            "name": "اختبار نافذة",
            "subject": self.subject.id,
            "lesson_ids": [self.lesson.id],
            "question_ids": [q.id for q in self.qs],
            "group_ids": [self.group.id],
            "is_published": True,
            "opens_at": opens.isoformat(),
            "closes_at": closes.isoformat(),
            "duration_mode": "whole",
            "duration_value": 45,
        }
        data.update(overrides)
        return data

    def test_rejects_past_date(self):
        past = datetime(2020, 1, 1, 16, 0, tzinfo=RIYADH)
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(
                opens_at=past.isoformat(),
                closes_at=(past + timedelta(hours=6)).isoformat(),
            ),
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("opens_at", res.data)

    def test_rejects_close_before_open(self):
        now = timezone.now().astimezone(RIYADH)
        day = (now + timedelta(days=1)).date()
        opens = datetime(day.year, day.month, day.day, 22, 0, tzinfo=RIYADH)
        closes = datetime(day.year, day.month, day.day, 16, 0, tzinfo=RIYADH)
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(opens_at=opens.isoformat(), closes_at=closes.isoformat()),
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("closes_at", res.data)

    def test_rejects_duration_longer_than_window(self):
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(duration_value=400),  # 400 min > 6h window
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("duration_value", res.data)

    def test_accepts_valid_window(self):
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(),
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data.get("is_published"))
        self.assertEqual(res.data.get("group_ids"), [self.group.id])

    def test_publish_requires_group(self):
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(group_ids=[]),
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("group_ids", res.data)

    def test_draft_allows_empty_groups(self):
        res = self.client.post(
            "/api/teacher-tests/",
            self._payload(is_published=False, group_ids=[]),
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertFalse(res.data.get("is_published"))
        self.assertEqual(res.data.get("group_ids") or [], [])

    def test_student_only_sees_assigned_group_tests(self):
        from groups.models import GroupStudent

        other = StudyGroup.objects.create(name="G-other-window")
        GroupTeacher.objects.create(
            group=other, teacher=self.teacher, subject=self.subject
        )
        mine = self.client.post(
            "/api/teacher-tests/",
            self._payload(name="لمجموعتي", group_ids=[self.group.id]),
            format="json",
        )
        self.assertEqual(mine.status_code, 201, mine.data)
        other_res = self.client.post(
            "/api/teacher-tests/",
            self._payload(name="لمجموعة أخرى", group_ids=[other.id]),
            format="json",
        )
        self.assertEqual(other_res.status_code, 201, other_res.data)

        student = User.objects.create_user(
            email="s-window@test.local",
            password="Passw0rd!",
            full_name="S",
            role=User.Role.STUDENT,
        )
        GroupStudent.objects.create(group=self.group, student=student)
        from billing.models import Subscription

        today = timezone.now().date()
        Subscription.objects.create(
            student=student,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )

        self.client.force_authenticate(user=student)
        listed = self.client.get(f"/api/teacher-tests/?subject={self.subject.id}")
        self.assertEqual(listed.status_code, 200, listed.data)
        rows = listed.data if isinstance(listed.data, list) else listed.data.get("results", [])
        names = {t["name"] for t in rows}
        self.assertIn("لمجموعتي", names)
        self.assertNotIn("لمجموعة أخرى", names)

    def test_update_published_test(self):
        """Medium #22: published tests can be edited (name / questions / window)."""
        created = self.client.post(
            "/api/teacher-tests/",
            self._payload(name="قبل التعديل"),
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        tid = created.data["id"]
        payload = self._payload(
            name="بعد التعديل",
            question_ids=[self.qs[0].id, self.qs[1].id],
        )
        updated = self.client.put(
            f"/api/teacher-tests/{tid}/",
            payload,
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["name"], "بعد التعديل")
        self.assertEqual(updated.data["question_count"], 2)
        got = self.client.get(f"/api/teacher-tests/{tid}/")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.data["name"], "بعد التعديل")
