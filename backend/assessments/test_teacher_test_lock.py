"""Critical #10 — finished teacher-test attempts cannot be retaken."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from assessments.models import CollectionQuestion, Exam, ExamAnswer, TeacherTest
from billing.models import Subscription
from catalog.models import Lesson, Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup

RIYADH = ZoneInfo("Asia/Riyadh")


class TeacherTestRetakeLockTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.subject = Subject.objects.create(
            name="كيمياء-قفل", slug="chem-lock", order=1
        )
        self.teacher = User.objects.create_user(
            email="t-lock@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
            taught_subject=self.subject,
        )
        self.student = User.objects.create_user(
            email="s-lock@test.local",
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
        self.group = StudyGroup.objects.create(name="G-lock")
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.subject
        )
        GroupStudent.objects.create(group=self.group, student=self.student)
        self.lesson = Lesson.objects.create(
            subject=self.subject,
            title="درس قفل",
            order_number=1,
            created_by=self.teacher,
        )
        self.qs = []
        for i in range(2):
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

        day = (timezone.now().astimezone(RIYADH) + timedelta(days=1)).date()
        opens = datetime(day.year, day.month, day.day, 10, 0, tzinfo=RIYADH)
        closes = datetime(day.year, day.month, day.day, 22, 0, tzinfo=RIYADH)
        self.client.force_authenticate(user=self.teacher)
        created = self.client.post(
            "/api/teacher-tests/",
            {
                "name": "اختبار قفل",
                "subject": self.subject.id,
                "lesson_ids": [self.lesson.id],
                "question_ids": [q.id for q in self.qs],
                "group_ids": [self.group.id],
                "is_published": True,
                "opens_at": opens.isoformat(),
                "closes_at": closes.isoformat(),
                "duration_mode": "whole",
                "duration_value": 45,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.tt_id = created.data["id"]
        # Open window now for taking the test
        tt = TeacherTest.objects.get(id=self.tt_id)
        tt.opens_at = timezone.now() - timedelta(hours=1)
        tt.closes_at = timezone.now() + timedelta(hours=3)
        tt.save(update_fields=["opens_at", "closes_at"])

    def test_cannot_retake_after_finish_and_lists_as_previous(self):
        self.client.force_authenticate(user=self.student)
        started = self.client.post(
            "/api/exams/teacher/",
            {"teacher_test": self.tt_id},
            format="json",
        )
        self.assertIn(started.status_code, (200, 201), started.data)
        exam_id = started.data["exam"]["id"]

        exam = Exam.objects.get(id=exam_id)
        for ans in exam.answers.select_related("question"):
            ans.selected_answer = ans.question.correct_answer
            ans.is_correct = True
            ans.save(update_fields=["selected_answer", "is_correct"])
        finish = self.client.post(f"/api/exams/{exam_id}/finish/", {}, format="json")
        self.assertEqual(finish.status_code, 200, finish.data)

        again = self.client.post(
            "/api/exams/teacher/",
            {"teacher_test": self.tt_id},
            format="json",
        )
        self.assertEqual(again.status_code, 403, again.data)
        self.assertEqual(again.data.get("my_exam_id"), exam_id)

        listed = self.client.get(f"/api/teacher-tests/?subject={self.subject.id}")
        self.assertEqual(listed.status_code, 200, listed.data)
        rows = listed.data if isinstance(listed.data, list) else listed.data.get("results", [])
        row = next(t for t in rows if t["id"] == self.tt_id)
        self.assertTrue(row.get("solved") or row.get("status") == "solved")
        self.assertEqual(row.get("my_exam_id"), exam_id)
        self.assertIsNotNone(row.get("my_score"))
