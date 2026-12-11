from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from assessments.models import (
    HomeworkQuestion,
    HomeworkSubLesson,
    LessonCollectionLink,
    StudentPracticeAnswer,
)
from billing.models import Subscription
from catalog.models import Lesson, Subject
from groups.models import GroupStudent, GroupTeacher, StudyGroup
from scheduling.models import Session


class DailyTasksPageAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.subject = Subject.objects.create(name="كيمياء-يومية", slug="chem-daily", order=1)
        self.admin = User.objects.create_user(
            email="a-daily@test.local",
            password="Passw0rd!",
            full_name="A",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.teacher = User.objects.create_user(
            email="t-daily@test.local",
            password="Passw0rd!",
            full_name="T",
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            email="s-daily@test.local",
            password="Passw0rd!",
            full_name="S",
            role=User.Role.STUDENT,
        )
        self.silver = User.objects.create_user(
            email="sil-daily@test.local",
            password="Passw0rd!",
            full_name="Sil",
            role=User.Role.STUDENT,
        )
        today = timezone.now().date()
        Subscription.objects.create(
            student=self.student,
            plan=Subscription.Plan.GOLD,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        Subscription.objects.create(
            student=self.silver,
            plan=Subscription.Plan.SILVER,
            start_date=today,
            end_date=today + timedelta(days=30),
        )
        self.group = StudyGroup.objects.create(name="DailyG", created_by=self.admin)
        GroupTeacher.objects.create(
            group=self.group, teacher=self.teacher, subject=self.subject
        )
        GroupStudent.objects.create(group=self.group, student=self.student)
        self.lesson = Lesson.objects.create(
            subject=self.subject, title="اتزان", order_number=1, created_by=self.admin
        )
        self.hw = HomeworkSubLesson.objects.create(
            lesson=self.lesson, title="واجب اتزان", order_number=1
        )
        self.qs = []
        for i in range(2):
            self.qs.append(
                HomeworkQuestion.objects.create(
                    subject=self.subject,
                    lesson=self.lesson,
                    homework_sub_lesson=self.hw,
                    created_by=self.admin,
                    text=f"س{i}",
                    options=[
                        {"key": "أ", "text": "1"},
                        {"key": "ب", "text": "2"},
                    ],
                    correct_answer="أ",
                    difficulty="easy",
                    order_number=i + 1,
                )
            )
        LessonCollectionLink.objects.create(
            lesson=self.lesson,
            collection_lesson=self.lesson,
            order_number=1,
        )
        start = timezone.now() - timedelta(hours=3)
        self.session = Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة",
            session_type=Session.SessionType.FOUNDATION,
            start_time=start,
            duration_minutes=60,
            lesson=self.lesson,
        )

    def test_silver_forbidden_gold_sees_tasks_completion(self):
        self.client.force_authenticate(user=self.silver)
        denied = self.client.get("/api/daily-tasks/")
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(user=self.student)
        page = self.client.get("/api/daily-tasks/")
        self.assertEqual(page.status_code, 200, page.data)
        self.assertGreaterEqual(page.data["today_total"], 1)
        hw = next(
            (t for t in page.data["today_tasks"] if t["type"] == "homework"), None
        )
        self.assertIsNotNone(hw)
        self.assertFalse(hw["is_done"])

        # Answer only one question → still not done
        a1 = self.client.post(
            "/api/practice-answers/",
            {
                "kind": "homework",
                "question_id": self.qs[0].id,
                "selected_answer": "أ",
            },
            format="json",
        )
        self.assertEqual(a1.status_code, 200, a1.data)
        page2 = self.client.get("/api/daily-tasks/")
        hw2 = next(t for t in page2.data["today_tasks"] if t["type"] == "homework")
        self.assertFalse(hw2["is_done"])

        # Answer all → done
        self.client.post(
            "/api/practice-answers/",
            {
                "kind": "homework",
                "question_id": self.qs[1].id,
                "selected_answer": "ب",
            },
            format="json",
        )
        page3 = self.client.get("/api/daily-tasks/")
        hw3 = next(t for t in page3.data["today_tasks"] if t["type"] == "homework")
        self.assertTrue(hw3["is_done"])
        self.assertEqual(
            StudentPracticeAnswer.objects.filter(student=self.student).count(), 2
        )

    def test_class_that_ends_after_midnight_stays_on_its_start_day(self):
        from core.time_rules import to_riyadh

        riyadh = ZoneInfo("Asia/Riyadh")
        today = to_riyadh(timezone.now()).date()
        yesterday = today - timedelta(days=1)
        start = datetime.combine(yesterday, time(22, 30), tzinfo=riyadh)
        self.session.start_time = start
        self.session.duration_minutes = 120
        self.session.save(update_fields=["start_time", "duration_minutes"])

        self.client.force_authenticate(user=self.student)
        page = self.client.get("/api/daily-tasks/")
        self.assertEqual(page.status_code, 200, page.data)
        self.assertEqual(page.data["today"], today.isoformat())
        self.assertEqual(page.data["today_total"], 0)
        row = next(p for p in page.data["past"] if p["date"] == yesterday.isoformat())
        self.assertGreaterEqual(row["total"], 1)

    def test_easy_gold_only_finishes_collection_task(self):
        """Required #1: easy+medium gold count; hard/silver ignored."""
        from assessments.models import CollectionQuestion

        def make(text, difficulty, tier):
            return CollectionQuestion.objects.create(
                subject=self.subject,
                lesson=self.lesson,
                created_by=self.admin,
                text=text,
                options=[{"key": "أ", "text": "1"}, {"key": "ب", "text": "2"}],
                correct_answer="أ",
                difficulty=difficulty,
                teacher_tier=tier,
                needs_review=False,
            )

        gold = [
            make("سهل ذهبي 1", "easy", "gold"),
            make("متوسط ذهبي", "medium", "gold"),
        ]
        make("صعب ذهبي", "hard", "gold")
        make("سهل فضي", "easy", "silver")

        self.client.force_authenticate(user=self.student)
        page = self.client.get("/api/daily-tasks/")
        col = next(t for t in page.data["today_tasks"] if t["type"] == "collection")
        self.assertEqual(col["question_count"], 2)
        self.assertIn("levels=easy,medium", col.get("href") or "")
        self.assertIn("tiers=gold", col.get("href") or "")
        self.assertFalse(col["is_done"])

        self.client.post(
            "/api/practice-answers/",
            {
                "kind": "collection",
                "question_id": gold[0].id,
                "selected_answer": "أ",
            },
            format="json",
        )
        page = self.client.get("/api/daily-tasks/")
        col = next(t for t in page.data["today_tasks"] if t["type"] == "collection")
        self.assertFalse(col["is_done"])

        self.client.post(
            "/api/practice-answers/",
            {
                "kind": "collection",
                "question_id": gold[1].id,
                "selected_answer": "ب",
            },
            format="json",
        )
        page = self.client.get("/api/daily-tasks/")
        col = next(t for t in page.data["today_tasks"] if t["type"] == "collection")
        self.assertTrue(col["is_done"])

    def test_collection_exam_answers_finish_easy_gold_task(self):
        from assessments.models import CollectionQuestion

        CollectionQuestion.objects.create(
            subject=self.subject,
            lesson=self.lesson,
            created_by=self.admin,
            text="سهل ذهبي",
            options=[{"key": "أ", "text": "1"}, {"key": "ب", "text": "2"}],
            correct_answer="أ",
            difficulty="easy",
            teacher_tier="gold",
            needs_review=False,
        )
        CollectionQuestion.objects.create(
            subject=self.subject,
            lesson=self.lesson,
            created_by=self.admin,
            text="صعب",
            options=[{"key": "أ", "text": "1"}, {"key": "ب", "text": "2"}],
            correct_answer="أ",
            difficulty="hard",
            teacher_tier="gold",
            needs_review=False,
        )
        self.client.force_authenticate(user=self.student)
        started = self.client.post(
            "/api/exams/simulator/",
            {
                "subjects": [self.subject.id],
                "lessons": [self.lesson.id],
                "take_all": True,
                "mode": "collection",
                "levels": ["easy"],
                "tiers": ["gold"],
                "review_mode": "immediate",
            },
            format="json",
        )
        self.assertEqual(started.status_code, 201, started.data)
        self.assertEqual(len(started.data["questions"]), 1)
        exam_id = started.data["exam"]["id"]
        saved = self.client.post(
            f"/api/exams/{exam_id}/answer/",
            {
                "answer_id": started.data["questions"][0]["answer_id"],
                "selected": "أ",
            },
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        page = self.client.get("/api/daily-tasks/")
        col = next(t for t in page.data["today_tasks"] if t["type"] == "collection")
        self.assertTrue(col["is_done"])
        done = self.client.get(
            f"/api/collection-completion/?subject={self.subject.id}"
        )
        self.assertIn(self.lesson.id, done.data["lessons"])

    def test_open_until_next_class_start_not_late_yet(self):
        """Past calendar day stays available until the next class starts."""
        from assessments.daily_tasks import _day_status, build_daily_tasks_page
        from scheduling.teacher_home import _student_late_days

        riyadh = ZoneInfo("Asia/Riyadh")
        # Monday class ended; next class Tuesday 18:00; "now" = Tuesday 10:00
        monday = datetime(2026, 3, 9, 18, 0, tzinfo=riyadh)
        tuesday_morning = datetime(2026, 3, 10, 10, 0, tzinfo=riyadh)
        tuesday_class = datetime(2026, 3, 10, 18, 0, tzinfo=riyadh)

        self.session.start_time = monday
        self.session.duration_minutes = 60
        self.session.save(update_fields=["start_time", "duration_minutes"])
        Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة الثلاثاء",
            session_type=Session.SessionType.FOUNDATION,
            start_time=tuesday_class,
            duration_minutes=60,
            lesson=self.lesson,
        )

        page = build_daily_tasks_page(self.student, now=tuesday_morning)
        self.assertEqual(page["today"], "2026-03-10")
        self.assertGreaterEqual(page["today_total"], 1)
        self.assertNotIn("لا مهام اليوم", page["message"])

        mon_row = next(p for p in page["past"] if p["date"] == "2026-03-09")
        self.assertEqual(mon_row["status"], "today")
        self.assertEqual(_student_late_days(self.student, tuesday_morning), 0)

        # After next class starts → Monday becomes late if still incomplete
        after_start = tuesday_class + timedelta(minutes=1)
        page2 = build_daily_tasks_page(self.student, now=after_start)
        mon_row2 = next(p for p in page2["past"] if p["date"] == "2026-03-09")
        self.assertEqual(mon_row2["status"], "late")
        self.assertGreaterEqual(_student_late_days(self.student, after_start), 1)

        st, _d, _t = _day_status(
            {"tasks": mon_row["tasks"]}, is_today=False, now=tuesday_morning
        )
        self.assertEqual(st, "today")

    def test_home_clears_prior_day_after_empty_class_ends(self):
        """Critical #17: after an ended class with no tasks, home must not keep yesterday."""
        from assessments.daily_tasks import current_daily_tasks_for_student
        from core.time_rules import snapshot_for_student

        riyadh = ZoneInfo("Asia/Riyadh")
        monday = datetime(2026, 3, 9, 18, 0, tzinfo=riyadh)
        tuesday_class = datetime(2026, 3, 10, 18, 0, tzinfo=riyadh)
        after_tuesday_end = tuesday_class + timedelta(minutes=61)

        self.session.start_time = monday
        self.session.duration_minutes = 60
        self.session.save(update_fields=["start_time", "duration_minutes"])

        empty_lesson = Lesson.objects.create(
            subject=self.subject,
            title="مقدمة بلا مهام",
            order_number=2,
            created_by=self.admin,
        )
        Session.objects.create(
            subject=self.subject,
            group=self.group,
            teacher=self.teacher,
            title="حصة بلا مهام",
            session_type=Session.SessionType.FOUNDATION,
            start_time=tuesday_class,
            duration_minutes=60,
            lesson=empty_lesson,
        )

        # Before Tuesday class ends → Monday tasks still current
        before = current_daily_tasks_for_student(
            self.student, now=tuesday_class - timedelta(hours=1)
        )
        self.assertGreaterEqual(len(before["tasks"]), 1)
        self.assertFalse(before["today_class_ended"])

        # After empty Tuesday class ends → empty «مهام اليوم»
        after = current_daily_tasks_for_student(self.student, now=after_tuesday_end)
        self.assertEqual(after["tasks"], [])
        self.assertTrue(after["today_class_ended"])

        snap = snapshot_for_student(self.student, now=after_tuesday_end)
        self.assertEqual(snap["current_daily_tasks"], [])
        self.assertTrue(snap["today_class_ended"])

    def test_streak_breaks_on_late_day(self):
        from assessments.daily_tasks import _day_status, _streak

        today = timezone.localdate()
        # Build synthetic day map: 3 complete, 1 late, 1 complete
        def bucket(done_on_time, total=2):
            tasks = []
            for i in range(total):
                tasks.append(
                    {
                        "is_done": i < done_on_time or done_on_time == total,
                        "on_time": True if done_on_time == total else (i < done_on_time),
                    }
                )
            # simplify: all done on time OR none
            if done_on_time == total:
                tasks = [{"is_done": True, "on_time": True} for _ in range(total)]
            elif done_on_time == 0:
                tasks = [{"is_done": False, "on_time": False} for _ in range(total)]
            else:
                tasks = [{"is_done": True, "on_time": True} for _ in range(done_on_time)]
                tasks += [
                    {"is_done": False, "on_time": False}
                    for _ in range(total - done_on_time)
                ]
            return {"tasks": tasks}

        days = {
            today - timedelta(days=4): bucket(2),
            today - timedelta(days=3): bucket(2),
            today - timedelta(days=2): bucket(2),
            today - timedelta(days=1): bucket(0),  # late
            today: bucket(2),
        }
        # streak should be 1 (today complete) — late yesterday breaks earlier chain
        self.assertEqual(_streak(days, today), 1)
        st, done, total = _day_status(days[today - timedelta(days=1)], is_today=False)
        self.assertEqual(st, "late")
