from datetime import timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from scheduling.lateness import student_lateness, teacher_lateness


class _Session:
    def __init__(self, start, teacher_joined=None):
        self.start_time = start
        self.teacher_joined_zoom_at = teacher_joined


class LatenessTests(SimpleTestCase):
    def test_teacher_five_minutes_is_on_time_and_six_is_late(self):
        start = timezone.now()
        on_time = teacher_lateness(_Session(start, start + timedelta(minutes=5)))
        late = teacher_lateness(_Session(start, start + timedelta(minutes=6)))
        self.assertEqual(on_time["label"], "في الموعد")
        self.assertEqual(late["label"], "متأخر 6 دقائق")

    def test_student_five_minutes_after_teacher_is_on_time_and_six_is_late(self):
        start = timezone.now()
        teacher_joined = start + timedelta(minutes=11)
        session = _Session(start, teacher_joined)
        on_time = student_lateness(session, teacher_joined + timedelta(minutes=5))
        late = student_lateness(session, teacher_joined + timedelta(minutes=6))
        self.assertEqual(on_time["label"], "في الموعد")
        self.assertEqual(late["label"], "متأخر 6 دقائق")

    def test_student_is_not_late_before_the_teacher_joins(self):
        start = timezone.now()
        result = student_lateness(_Session(start), start + timedelta(minutes=20))
        self.assertFalse(result["late"])
        self.assertNotIn("متأخر", result["label"])
