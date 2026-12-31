from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Session(models.Model):
    """A live class session (BBB join is separate — do not change BBB code)."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "مجدولة"
        LIVE = "live", "مباشر الآن"
        DONE = "done", "منتهية"

    class SessionType(models.TextChoices):
        FOUNDATION = "foundation", "تأسيس"
        EXTRA = "extra", "حصة إضافية"

    title = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="اسم اختياري للحصة (مثال: مراجعة الباب الأول)",
    )
    title_override = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="عنوان حر لحصص إضافية يكتبه المدير",
    )
    session_type = models.CharField(
        max_length=20,
        choices=SessionType.choices,
        default=SessionType.FOUNDATION,
        db_index=True,
    )
    subject = models.ForeignKey(
        "catalog.Subject", related_name="sessions", on_delete=models.CASCADE
    )
    lesson = models.ForeignKey(
        "catalog.Lesson",
        related_name="sessions",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="اختياري — ربط عرضي بحصة التأسيس التي تكمّلها الإضافية",
    )
    group = models.ForeignKey(
        "groups.StudyGroup",
        related_name="sessions",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="sessions",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    teacher_name = models.CharField(max_length=120, blank=True)
    start_time = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=60)
    zoom_link = models.URLField(blank=True)
    # BigBlueButton meeting id generated from the timetable row (admin-owned).
    bbb_meeting_id = models.CharField(max_length=80, blank=True, default="")
    teacher_joined_zoom = models.BooleanField(
        default=False,
        help_text="هل سجّل المدرس دخوله إلى Zoom لهذه الحصة",
    )
    teacher_joined_zoom_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    # Stub until Task 30 (class_ratings). Non-null = rating saved.
    rated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="متى حُفظ تقييم الحصة (مهمة 30 ستبني class_ratings)",
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.SCHEDULED
    )

    class Meta:
        ordering = ["start_time"]

    def __str__(self):
        label = self.title or self.subject.name
        return f"{label} @ {self.start_time:%Y-%m-%d %H:%M}"

    @property
    def display_title(self):
        override = (self.title_override or "").strip()
        if override:
            return override
        return (self.title or "").strip() or self.subject.name

    @property
    def is_extra(self):
        return self.session_type == self.SessionType.EXTRA

    @property
    def end_time(self):
        mins = self.duration_minutes or 60
        return self.start_time + timedelta(minutes=mins)

    def compute_status(self, now=None):
        """Derive status from the clock so «مباشر» cannot stick after the session ends."""
        now = now or timezone.now()
        if now < self.start_time:
            return self.Status.SCHEDULED
        if now <= self.end_time:
            return self.Status.LIVE
        return self.Status.DONE


_last_status_sync = 0.0


def sync_session_statuses(queryset=None):
    """
    Persist time-based status for sessions that are still open.
    Marks ended sessions as done; marks in-progress ones as live.

    Only inspects rows that could change (already started or marked live),
    so listing the schedule stays cheap as the timetable grows.
    A full pass more than once every 45 seconds just repeats the same writes.
    """
    global _last_status_sync
    import time

    tick = time.monotonic()
    if tick - _last_status_sync < 45:
        return
    _last_status_sync = tick
    now = timezone.now()
    qs = queryset if queryset is not None else Session.objects.all()
    rows = list(
        qs.exclude(status=Session.Status.DONE)
        .filter(models.Q(start_time__lte=now) | models.Q(status=Session.Status.LIVE))
        .only("id", "start_time", "duration_minutes", "status")
    )
    # A rescheduled class must leave «منتهية» and show on the timetable again.
    rows.extend(
        Session.objects.filter(status=Session.Status.DONE, start_time__gt=now).only(
            "id", "start_time", "duration_minutes", "status"
        )
    )
    done_ids = []
    live_ids = []
    scheduled_ids = []
    for s in rows:
        computed = s.compute_status(now)
        if computed == s.status:
            continue
        if computed == Session.Status.DONE:
            done_ids.append(s.id)
        elif computed == Session.Status.LIVE:
            live_ids.append(s.id)
        elif computed == Session.Status.SCHEDULED:
            scheduled_ids.append(s.id)
    if done_ids:
        Session.objects.filter(id__in=done_ids).update(status=Session.Status.DONE)
        now_done = timezone.now()
        Session.objects.filter(id__in=done_ids, ended_at__isnull=True).update(ended_at=now_done)
    if live_ids:
        Session.objects.filter(id__in=live_ids).update(status=Session.Status.LIVE)
    if scheduled_ids:
        Session.objects.filter(id__in=scheduled_ids).update(
            status=Session.Status.SCHEDULED
        )


class TeacherAvailability(models.Model):
    """Weekly availability slots for a teacher (Asia/Riyadh windows)."""

    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="availability_slots",
        on_delete=models.CASCADE,
    )
    # Saturday that starts this week (Asia/Riyadh). Each week is edited on its own.
    week_start = models.DateField(null=True, blank=True, db_index=True)
    # Python weekday: Monday=0 … Sunday=6
    weekday = models.PositiveSmallIntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["week_start", "weekday", "start_time", "id"]
        verbose_name_plural = "teacher availabilities"

    def __str__(self):
        return f"{self.teacher_id} · {self.weekday} {self.start_time}-{self.end_time}"

    @staticmethod
    def allowed_window(weekday):
        """Every day is open from 09:00 to 23:59. 24:00 is accepted as the end of the day."""
        from datetime import time

        return time(9, 0), time(23, 59)

    def duration_hours(self):
        from datetime import datetime, date

        start = datetime.combine(date.min, self.start_time)
        end = datetime.combine(date.min, self.end_time)
        return (end - start).total_seconds() / 3600.0


class AdminClosedWindow(models.Model):
    """Times the admin closes for a teacher in one specific week."""

    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="closed_windows",
        on_delete=models.CASCADE,
    )
    week_start = models.DateField(db_index=True)
    weekday = models.PositiveSmallIntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["week_start", "weekday", "start_time", "id"]

    def __str__(self):
        return (
            f"{self.teacher_id} · {self.week_start} · "
            f"{self.weekday} {self.start_time}-{self.end_time}"
        )


class ScheduleLock(models.Model):
    """Admin lock for all groups or selected groups. Empty groups means everyone."""

    groups = models.ManyToManyField("groups.StudyGroup", blank=True, related_name="schedule_locks")
    weekdays = models.JSONField(default=list)
    start_time = models.TimeField()
    end_time = models.TimeField()
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    except_from = models.DateField(null=True, blank=True)
    except_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class SessionAttendance(models.Model):
    """Present / absent mark for a student in a live session."""

    class Status(models.TextChoices):
        PRESENT = "present", "حاضر"
        ABSENT = "absent", "غائب"

    class StatusSource(models.TextChoices):
        AUTO = "auto", "تلقائي (دخول الحصة)"
        TEACHER = "teacher", "المدرس"

    session = models.ForeignKey(
        Session, related_name="attendances", on_delete=models.CASCADE
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="session_attendances",
        on_delete=models.CASCADE,
    )
    status = models.CharField(max_length=10, choices=Status.choices)
    status_source = models.CharField(
        max_length=10,
        choices=StatusSource.choices,
        default=StatusSource.AUTO,
    )
    joined_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    duration_min = models.PositiveIntegerField(default=0)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="attendance_marks",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    marked_at = models.DateTimeField(auto_now=True)
    note = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        unique_together = ("session", "student")
        ordering = ["student__full_name", "student_id"]

    def __str__(self):
        return f"{self.student_id} @ session {self.session_id}: {self.status}"


class ClassRating(models.Model):
    """Session rating header (Task 30 / B3)."""

    class Status(models.TextChoices):
        DRAFT = "draft", "مسودة"
        SAVED = "saved", "محفوظ"

    session = models.OneToOneField(
        Session, related_name="class_rating", on_delete=models.CASCADE
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.DRAFT
    )
    general_note = models.TextField(blank=True, default="")
    saved_at = models.DateTimeField(null=True, blank=True)
    reports_sent_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last time parent Telegram reports were sent for this save",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="class_ratings_updated",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"rating session={self.session_id} ({self.status})"


class StudentClassRating(models.Model):
    """Per-student stars/tags/note for a class rating."""

    TAG_CHOICES = (
        "متفاعل",
        "ملتزم بالواجب",
        "يحتاج متابعة",
        "شارك بالإجابة",
    )

    class_rating = models.ForeignKey(
        ClassRating, related_name="student_rows", on_delete=models.CASCADE
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="class_ratings",
        on_delete=models.CASCADE,
    )
    stars = models.PositiveSmallIntegerField(default=0)
    tags = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True, default="")

    class Meta:
        unique_together = ("class_rating", "student")

    def __str__(self):
        return f"student={self.student_id} stars={self.stars}"
