from datetime import timedelta

from django.db.models import Count, Q
from rest_framework import serializers

from core.time_rules import RIYADH

from .models import AdminClosedWindow, Session, SessionAttendance, TeacherAvailability
from .weeks import saturday_of


class SessionSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    subject_theme_key = serializers.SerializerMethodField()
    group_name = serializers.CharField(source="group.name", read_only=True, default="")
    display_title = serializers.CharField(read_only=True)
    session_number = serializers.SerializerMethodField()
    my_attendance = serializers.SerializerMethodField()
    attendance_summary = serializers.SerializerMethodField()
    bbb_configured = serializers.SerializerMethodField()
    join_mode = serializers.SerializerMethodField()
    can_join = serializers.SerializerMethodField()
    join_hint = serializers.SerializerMethodField()
    teacher_joined_at = serializers.SerializerMethodField()
    teacher_lateness = serializers.SerializerMethodField()
    is_extra = serializers.BooleanField(read_only=True)
    # datetime-local has no offset. Always read and write it as Asia/Riyadh,
    # so a class entered for today is not stored as the next Riyadh day.
    start_time = serializers.DateTimeField(default_timezone=RIYADH)
    lesson_title = serializers.CharField(source="lesson.title", read_only=True, default="")

    class Meta:
        model = Session
        fields = [
            "id",
            "title",
            "title_override",
            "session_type",
            "display_title",
            "is_extra",
            "subject",
            "subject_name",
            "subject_theme_key",
            "lesson",
            "lesson_title",
            "group",
            "group_name",
            "teacher",
            "teacher_name",
            "start_time",
            "duration_minutes",
            "zoom_link",
            "bbb_meeting_id",
            "bbb_configured",
            "join_mode",
            "can_join",
            "join_hint",
            "teacher_joined_zoom",
            "teacher_joined_zoom_at",
            "teacher_joined_at",
            "ended_at",
            "teacher_lateness",
            "status",
            "session_number",
            "my_attendance",
            "attendance_summary",
        ]
        read_only_fields = [
            "id",
            "display_title",
            "is_extra",
            "subject_name",
            "subject_theme_key",
            "lesson_title",
            "group_name",
            "teacher_name",
            "session_number",
            "my_attendance",
            "attendance_summary",
            "teacher_joined_zoom",
            "teacher_joined_zoom_at",
            "teacher_joined_at",
            "ended_at",
            "teacher_lateness",
            "bbb_meeting_id",
            "bbb_configured",
            "join_mode",
            "can_join",
            "join_hint",
        ]

    def get_subject_theme_key(self, obj):
        subject = getattr(obj, "subject", None)
        return getattr(subject, "theme_key", "") or ""

    def get_teacher_joined_at(self, obj):
        return obj.teacher_joined_zoom_at

    def get_teacher_lateness(self, obj):
        from scheduling.lateness import teacher_lateness

        return teacher_lateness(obj)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        name = data.get("teacher_name")
        if not (isinstance(name, str) and name.strip()) and getattr(instance, "teacher_id", None):
            teacher = getattr(instance, "teacher", None)
            full_name = getattr(teacher, "full_name", "") if teacher else ""
            if isinstance(full_name, str) and full_name.strip():
                data["teacher_name"] = full_name.strip()
        return data

    def _build_session_numbers(self):
        """Number sessions chronologically within each subject (+ group)."""
        cache = self.context.get("_session_numbers")
        if cache is not None:
            return cache
        cache = {}
        qs = self.context.get("numbering_qs")
        if qs is None:
            self.context["_session_numbers"] = cache
            return cache
        # Number foundation classes only — extras keep a badge, not a foundation index.
        rows = (
            qs.filter(session_type=Session.SessionType.FOUNDATION)
            .order_by("start_time", "id")
            .values_list("id", "subject_id", "group_id")
        )
        counters = {}
        for sid, subject_id, group_id in rows:
            key = (subject_id, group_id)
            counters[key] = counters.get(key, 0) + 1
            cache[sid] = counters[key]
        self.context["_session_numbers"] = cache
        return cache

    def _bbb_on(self):
        flag = self.context.get("_bbb_on")
        if flag is None:
            from .bbb import configured

            flag = bool(configured())
            self.context["_bbb_on"] = flag
        return flag

    def get_bbb_configured(self, obj):
        return self._bbb_on()

    def get_join_mode(self, obj):
        if self._bbb_on() or obj.bbb_meeting_id:
            return "bbb"
        if obj.zoom_link:
            return "zoom"
        return "none"

    def _join_user(self):
        request = self.context.get("request")
        return getattr(request, "user", None)

    def get_can_join(self, obj):
        """Critical #18: same join gate the /join/ action enforces."""
        from django.utils import timezone

        from core.time_rules import (
            student_can_join_live,
            teacher_can_join_live,
        )

        user = self._join_user()
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        now = timezone.now()
        if getattr(user, "is_admin_role", False):
            from core.time_rules import session_ended

            return not session_ended(obj, now)
        if getattr(user, "is_student", False):
            return student_can_join_live(obj, now)
        if getattr(user, "is_teacher", False):
            return teacher_can_join_live(obj, now)
        return False

    def get_join_hint(self, obj):
        """Arabic label when the join button must stay disabled."""
        from django.utils import timezone

        from core.time_rules import (
            class_state,
            session_ended,
            student_can_join_live,
            teacher_can_join_live,
            to_riyadh,
        )

        user = self._join_user()
        now = timezone.now()
        if session_ended(obj, now):
            return "انتهت الحصة"
        if user is not None and getattr(user, "is_student", False):
            if student_can_join_live(obj, now):
                return ""
            state = class_state(obj, now)
            if state == "waiting_teacher":
                return "ستبدأ قريبًا"
            local = to_riyadh(obj.start_time)
            if local is None:
                return "لم تبدأ بعد"
            weekdays = (
                "الاثنين",
                "الثلاثاء",
                "الأربعاء",
                "الخميس",
                "الجمعة",
                "السبت",
                "الأحد",
            )
            wd = weekdays[local.weekday()]
            hour = local.hour % 12 or 12
            minute = local.minute
            ampm = "م" if local.hour >= 12 else "ص"
            return f"تبدأ {wd} {hour}:{minute:02d} {ampm}"
        if user is not None and (
            getattr(user, "is_teacher", False) or getattr(user, "is_admin_role", False)
        ):
            if teacher_can_join_live(obj, now) or getattr(user, "is_admin_role", False):
                return ""
            return "يُفعَّل قبل الموعد بـ 10 دقائق"
        return "لم تبدأ بعد"

    def get_session_number(self, obj):
        if getattr(obj, "session_type", None) == Session.SessionType.EXTRA:
            return None
        cache = self._build_session_numbers()
        if obj.id in cache:
            return cache[obj.id]
        earlier = Session.objects.filter(
            subject_id=obj.subject_id, session_type=Session.SessionType.FOUNDATION
        )
        if obj.group_id:
            earlier = earlier.filter(group_id=obj.group_id)
        else:
            earlier = earlier.filter(group_id__isnull=True)
        return earlier.filter(
            Q(start_time__lt=obj.start_time)
            | Q(start_time=obj.start_time, id__lte=obj.id)
        ).count()

    def get_my_attendance(self, obj):
        """Student's own present/absent status (null if not marked)."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or not getattr(user, "is_student", False):
            return None
        amap = self.context.get("my_attendance_map")
        if amap is not None:
            return amap.get(obj.id)
        row = SessionAttendance.objects.filter(session=obj, student=user).first()
        return row.status if row else None

    def get_attendance_summary(self, obj):
        """Teacher/admin quick counts; students get null."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return None
        if not (user.is_teacher or user.is_admin_role):
            return None
        smap = self.context.get("attendance_summary_map")
        if smap is not None:
            return smap.get(
                obj.id,
                {"recorded": False, "present": 0, "absent": 0, "total_marked": 0},
            )
        present = obj.attendances.filter(status=SessionAttendance.Status.PRESENT).count()
        absent = obj.attendances.filter(status=SessionAttendance.Status.ABSENT).count()
        total = present + absent
        return {
            "recorded": total > 0,
            "present": present,
            "absent": absent,
            "total_marked": total,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return
        # Teachers may only write Zoom (+ status + Zoom presence); schedule fields stay read-only.
        if user.is_teacher and not user.is_admin_role:
            for name in (
                "title",
                "title_override",
                "session_type",
                "lesson",
                "subject",
                "group",
                "teacher",
                "start_time",
                "duration_minutes",
            ):
                if name in self.fields:
                    self.fields[name].read_only = True
            if "teacher_joined_zoom" in self.fields:
                self.fields["teacher_joined_zoom"].read_only = False

    def validate(self, attrs):
        """Hard-reject overlapping sessions for the same teacher (any group/subject)."""
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        duration = (
            attrs.get(
                "duration_minutes", getattr(self.instance, "duration_minutes", 60)
            )
            or 60
        )
        teacher = attrs.get("teacher", getattr(self.instance, "teacher", None))
        group = attrs.get("group", getattr(self.instance, "group", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))
        # Admin create payload often omits teacher; resolve from group+subject
        # before overlap checks (teacher is assigned later in perform_create).
        if not teacher and group and subject:
            from groups.models import GroupTeacher

            link = (
                GroupTeacher.objects.filter(group=group, subject=subject)
                .select_related("teacher")
                .first()
            )
            if link:
                teacher = link.teacher
                attrs["teacher"] = teacher
        session_type = attrs.get(
            "session_type", getattr(self.instance, "session_type", Session.SessionType.FOUNDATION)
        )
        title_override = attrs.get(
            "title_override", getattr(self.instance, "title_override", "")
        )
        if session_type == Session.SessionType.EXTRA and not (title_override or "").strip():
            raise serializers.ValidationError(
                {"title_override": "عنوان الحصة الإضافية مطلوب (يكتبه المدير)."}
            )
        lesson = attrs.get("lesson", getattr(self.instance, "lesson", None))
        if (
            (self.instance is None or not getattr(self.instance, "pk", None))
            and session_type != Session.SessionType.EXTRA
            and not lesson
        ):
            raise serializers.ValidationError({"lesson": "اختر الدرس"})
        if lesson and subject and getattr(lesson, "subject_id", None) not in (None, getattr(subject, "id", subject)):
            raise serializers.ValidationError({"lesson": "الدرس لا يتبع المادة المختارة"})
        if not start:
            return attrs

        # Critical #5: availability / overlap only when creating or changing the slot.
        # Title/status/name edits must save even if the teacher has no windows this week.
        # (PATCH often re-sends start_time unchanged — compare values, not keys.)
        is_create = self.instance is None or not getattr(self.instance, "pk", None)

        def _schedule_changed():
            if is_create:
                return True
            if "start_time" in attrs and attrs["start_time"] is not None:
                old = self.instance.start_time
                new = attrs["start_time"]
                if old is None or abs((new - old).total_seconds()) > 1:
                    return True
            if "duration_minutes" in attrs:
                old_d = int(self.instance.duration_minutes or 60)
                new_d = int(attrs.get("duration_minutes") or 60)
                if new_d != old_d:
                    return True
            return False

        if not _schedule_changed():
            return attrs

        end = start + timedelta(minutes=duration)
        qs = Session.objects.all()
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        teacher_id = getattr(teacher, "id", teacher) if teacher else None
        group_id = getattr(group, "id", group) if group else None

        def _overlaps(row):
            row_end = row.start_time + timedelta(minutes=row.duration_minutes or 60)
            return row.start_time < end and row_end > start

        def _label(row):
            return (
                (row.title_override or "").strip()
                or (row.title or "").strip()
                or (row.subject.name if row.subject_id else "")
                or f"#{row.id}"
            )

        def _clock(moment):
            hour = moment.hour
            suffix = "ص" if hour < 12 else "م"
            return f"{hour % 12 or 12}:{moment.minute:02d} {suffix}"

        def _when(row):
            local = row.start_time
            try:
                from core.time_rules import to_riyadh

                local = to_riyadh(row.start_time) or row.start_time
            except Exception:
                pass
            end_local = local + timedelta(minutes=row.duration_minutes or 60)
            return f"{_clock(local)} - {_clock(end_local)}"

        # Include long sessions that started earlier but still cover this slot.
        lookback = start - timedelta(hours=36)
        if teacher_id:
            for row in qs.filter(teacher_id=teacher_id, start_time__lt=end, start_time__gte=lookback):
                if not _overlaps(row):
                    continue
                raise serializers.ValidationError(
                    {
                        "start_time": (
                            f"{getattr(row.teacher, 'full_name', '') or 'المدرس'} مع "
                            f"{getattr(row.group, 'name', '') or 'مجموعة أخرى'} "
                            f"من {_when(row)}"
                        )
                    }
                )
        if group_id:
            for row in qs.filter(group_id=group_id, start_time__lt=end, start_time__gte=lookback):
                if not _overlaps(row):
                    continue
                if teacher_id and row.teacher_id == teacher_id:
                    continue  # already reported above
                raise serializers.ValidationError(
                    {
                        "start_time": (
                            f"لا يمكن جدولة حصة متعارضة مع حصة «{_label(row)}» "
                            f"لنفس المجموعة ({_when(row)})."
                        )
                    }
                )

        # The class must sit inside this week's saved windows, and outside admin closures.
        if teacher_id:
            from core.time_rules import to_riyadh

            local_start = to_riyadh(start) or start
            local_end = to_riyadh(end) or end
            weekday = local_start.weekday()
            week = saturday_of(local_start.date())
            st = local_start.time().replace(second=0, microsecond=0)
            et = local_end.time().replace(second=0, microsecond=0)
            day_names = (
                "الاثنين",
                "الثلاثاء",
                "الأربعاء",
                "الخميس",
                "الجمعة",
                "السبت",
                "الأحد",
            )
            day_label = day_names[weekday]

            def _fmt(t):
                h, m = t.hour, t.minute
                suffix = "ص" if h < 12 else "م"
                h12 = h % 12 or 12
                return f"{h12}:{m:02d} {suffix}"

            closed = list(
                AdminClosedWindow.objects.filter(
                    teacher_id=teacher_id, week_start=week, weekday=weekday
                )
            )
            blocked = any(row.start_time < et and row.end_time > st for row in closed)
            from scheduling.locks import group_is_locked

            group_id = attrs.get("group").id if attrs.get("group") is not None else getattr(self.instance, "group_id", None)
            if group_id and group_is_locked(group_id, local_start.date(), st, et):
                blocked = True
            if blocked:
                raise serializers.ValidationError(
                    {
                        "start_time": (
                            f"هذا الوقت مغلق من الإدارة يوم {day_label} في هذا الأسبوع."
                        )
                    }
                )

            week_slots = TeacherAvailability.objects.filter(
                teacher_id=teacher_id, week_start=week
            )
            slots = list(week_slots.filter(weekday=weekday).order_by("start_time"))
            if not slots:
                if not week_slots.exists():
                    raise serializers.ValidationError(
                        {
                            "start_time": (
                                "المدرس لم يحدد مواعيده لهذا الأسبوع. "
                                "يحدد كل أسبوع على حدة."
                            )
                        }
                    )
                raise serializers.ValidationError(
                    {
                        "start_time": (
                            f"المدرس غير متاح في هذا الوقت · لا توجد فترات يوم {day_label}."
                        )
                    }
                )
            ok = any(slot.start_time <= st and slot.end_time >= et for slot in slots)
            if not ok:
                windows = " · ".join(
                    f"{_fmt(s.start_time)}–{_fmt(s.end_time)}" for s in slots
                )
                raise serializers.ValidationError(
                    {
                        "start_time": (
                            f"المدرس غير متاح في هذا الوقت · فتراته يوم {day_label}: {windows}"
                        )
                    }
                )
        return attrs


class TeacherAvailabilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = TeacherAvailability
        fields = ["id", "week_start", "weekday", "start_time", "end_time"]
        read_only_fields = ["id", "week_start"]

    def validate(self, attrs):
        weekday = attrs.get("weekday", getattr(self.instance, "weekday", None))
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if weekday is None or not start or not end:
            raise serializers.ValidationError("اليوم والوقت مطلوبان")
        if str(attrs.get("end_time") or "") in ("24:00", "24:00:00"):
            from datetime import time as dt_time

            end = dt_time(23, 59)
            attrs["end_time"] = end
        if end <= start:
            raise serializers.ValidationError("وقت النهاية يجب أن يكون بعد البداية")
        win_start, win_end = TeacherAvailability.allowed_window(int(weekday))
        if start < win_start or end > win_end:
            raise serializers.ValidationError(
                "خارج النافذة المسموحة: من 9 صباحًا إلى 12 منتصف الليل (توقيت السعودية)."
            )
        from datetime import datetime, date

        hours = (
            datetime.combine(date.min, end) - datetime.combine(date.min, start)
        ).total_seconds() / 3600.0
        if hours < 2:
            raise serializers.ValidationError(
                "كل فترة متاحة يجب ألا تقل عن ساعتين متتاليتين."
            )
        return attrs


class SessionAttendanceRecordSerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    full_name = serializers.CharField(required=False, allow_blank=True)
    status = serializers.ChoiceField(
        choices=SessionAttendance.Status.choices, allow_null=True, required=False
    )
    note = serializers.CharField(required=False, allow_blank=True, default="")
