from django.conf import settings
from django.db import models
from django.db.models import Q
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from catalog.models import Lesson, Subject
from catalog.serializers import LessonListSerializer, SubjectSerializer, annotate_lesson_list
from .models import MarketingConfig, VideoView
from .permissions import IsAdmin
from .services import signed_embed_url


def _client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def home_free_content(request):
    """Public: subjects + one free-preview lesson per subject for the home page."""
    from catalog.models import LessonSection

    subjects = list(Subject.objects.all())
    candidates = annotate_lesson_list(
        Lesson.objects.filter(
            Q(is_free_preview=True) | Q(order_number=1),
            is_archived=False,
        ).select_related("subject")
    ).order_by("subject_id", "-is_free_preview", "order_number", "id")

    free_by_subject = {}
    for lesson in candidates:
        sid = lesson.subject_id
        current = free_by_subject.get(sid)
        if current is None:
            free_by_subject[sid] = lesson
        elif lesson.is_free_preview and not current.is_free_preview:
            free_by_subject[sid] = lesson

    lessons = [free_by_subject[s.id] for s in subjects if s.id in free_by_subject]
    payload = LessonListSerializer(
        lessons, many=True, context={"request": request}
    ).data

    # If the lesson itself has no video, fall back to the first section video.
    missing_ids = [row["id"] for row in payload if not row.get("bunny_video_id")]
    section_vids = {}
    if missing_ids:
        for sec in (
            LessonSection.objects.filter(lesson_id__in=missing_ids)
            .exclude(bunny_video_id="")
            .order_by("lesson_id", "order_number", "id")
            .only("lesson_id", "bunny_video_id")
        ):
            section_vids.setdefault(sec.lesson_id, sec.bunny_video_id)

    for row in payload:
        preview = row.get("bunny_video_id") or section_vids.get(row["id"], "")
        row["preview_bunny_id"] = preview

    # Public visitors must not receive a direct video link or a Drive URL.
    if not getattr(request.user, "is_authenticated", False):
        for row in payload:
            for key in ("bunny_video_id", "preview_bunny_id", "pdf_url"):
                value = str(row.get(key) or "")
                if "://" in value or "drive.google" in value or "docs.google" in value:
                    row[key] = ""

    return Response(
        {
            "subjects": SubjectSerializer(subjects, many=True).data,
            "free_lessons": payload,
            "free_question_limit": settings.FREE_TIER_QUESTION_LIMIT,
        }
    )



@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def health(request):
    """Keep Render and Neon awake. A ping that never touches the DB leaves Neon asleep."""
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return Response({"ok": False}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def video_token(request, bunny_id):
    """
    Returns a signed embed URL for a video, enforcing access:
    - First / free-preview lesson: anyone (visitors + non-activated accounts).
    - Any other video: authenticated teacher/admin, or student with active sub.
    """
    from core.access import lesson_is_free_preview, user_has_full_content_access

    lesson = (
        Lesson.objects.filter(bunny_video_id=bunny_id, is_archived=False)
        .order_by("order_number")
        .first()
    )
    is_free = lesson_is_free_preview(lesson) if lesson else False

    user = request.user if request.user.is_authenticated else None

    from core.access import student_subject_allowed, student_trial_expired_unpaid

    if user is not None and lesson is not None and not student_subject_allowed(user, lesson.subject):
        return Response({"detail": "غير مشمولة في خطتك"}, status=status.HTTP_403_FORBIDDEN)
    if user is not None and student_trial_expired_unpaid(user):
        return Response(
            {"detail": "انتهى الأسبوع المجاني. صفحة الدفع ما زالت متاحة."},
            status=status.HTTP_403_FORBIDDEN,
        )
    allowed = is_free or user_has_full_content_access(user)

    if not allowed:
        return Response(
            {"detail": "هذا الفيديو يتطلب تفعيل الحساب من الإدارة أو الاشتراك."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if user is not None and lesson is not None:
        from core.time_rules import lesson_is_schedule_locked, lesson_unlock_datetime, to_riyadh

        if lesson_is_schedule_locked(user, lesson):
            when = lesson_unlock_datetime(user, lesson)
            detail = "هذا الدرس مقفل حتى موعد حصته في جدول مجموعتك."
            if when:
                local = to_riyadh(when)
                detail = f"هذا الدرس هيفتح يوم {local.day}/{local.month}."
            return Response({"detail": detail}, status=status.HTTP_403_FORBIDDEN)

    if user is not None:
        VideoView.objects.create(
            user=user,
            bunny_video_id=bunny_id,
            ip_address=_client_ip(request),
            device_fingerprint=request.headers.get("X-Device-Id", ""),
        )

    payload = signed_embed_url(bunny_id)
    payload["is_free"] = is_free
    return Response(payload)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def teacher_assignments(request):
    """(group, subject) pairs the current teacher is allowed to schedule for."""
    from groups.models import GroupTeacher

    user = request.user
    if user.is_admin_role:
        links = GroupTeacher.objects.all().select_related("group", "subject")
    elif user.is_teacher:
        links = GroupTeacher.objects.filter(teacher=user).select_related(
            "group", "subject"
        )
    else:
        return Response([])
    data = [
        {
            "group_id": l.group_id,
            "group_name": l.group.name,
            "subject_id": l.subject_id,
            "subject_name": l.subject.name,
        }
        for l in links
    ]
    return Response(data)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def next_session(request):
    """
    The next upcoming live session via shared time-rules (brief 0.4).
    Silver students: Gold-only — empty payload (UI must hide next-class card).
    """
    from django.db.models import Q
    from django.utils import timezone
    from scheduling.models import Session, sync_session_statuses
    from scheduling.serializers import SessionSerializer
    from groups.models import GroupTeacher
    from core.plans import is_silver_student
    from core.time_rules import class_state, next_class_for_student, to_riyadh

    user = request.user
    now = timezone.now()

    if user.is_student and is_silver_student(user):
        from core.plans import assert_gold_feature

        assert_gold_feature(user, "كارت الحصة القادمة")

    my_subjects = []
    session = None
    time_rules = None
    if user.is_student:
        # The home card only needs the next class. Building every daily task
        # here made the page, and the 20s refresh, wait on the whole task bank.
        session = next_class_for_student(user, now)
        next_class = None
        if session is not None:
            next_class = {
                "id": session.id,
                "state": class_state(session, now),
                "subject_name": session.subject.name if session.subject_id else "",
                "title": session.display_title,
                "start_time": session.start_time,
                "end_time": session.end_time,
            }
        time_rules = {
            "now_riyadh": to_riyadh(now).isoformat() if now else None,
            "next_class": next_class,
        }
    else:
        sync_session_statuses(
            Session.objects.exclude(status=Session.Status.DONE).filter(
                Q(start_time__lte=now) | Q(status=Session.Status.LIVE)
            )
        )
        qs = Session.objects.filter(
            Q(status=Session.Status.LIVE)
            | (Q(start_time__gte=now) & ~Q(status=Session.Status.DONE))
        ).select_related("subject")
        if user.is_teacher:
            links = GroupTeacher.objects.filter(teacher=user).select_related("subject")
            my_subjects = sorted({l.subject.name for l in links})
            group_ids = list(links.values_list("group_id", flat=True))
            subject_ids = list(links.values_list("subject_id", flat=True))
            qs = qs.filter(
                models.Q(teacher=user)
                | (
                    models.Q(group_id__in=group_ids)
                    & models.Q(subject_id__in=subject_ids)
                )
            ).distinct()
        session = qs.order_by("start_time").first()

    return Response(
        {
            "session": SessionSerializer(session).data if session else None,
            "teaches_subjects": my_subjects,
            "role": user.role,
            "time_rules": time_rules,
        }
    )


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def time_rules_snapshot(request):
    """Shared time-rules endpoint (brief 0.4) for home / locks / tasks."""
    from core.plans import is_silver_student
    from core.time_rules import snapshot_for_student

    user = request.user
    if not user.is_student:
        return Response({"detail": "للطلاب فقط"}, status=400)
    if is_silver_student(user):
        from core.plans import assert_gold_feature

        assert_gold_feature(user, "المهام اليومية وقواعد الوقت")
    snap = snapshot_for_student(user)
    return Response(
        {
            "now_riyadh": snap.get("now_riyadh"),
            "group_ids": snap.get("group_ids"),
            "next_class": snap.get("next_class"),
            "lessons_taken": snap.get("lessons_taken"),
            "released_tasks": snap.get("released_tasks"),
            "current_daily_tasks": snap.get("current_daily_tasks"),
            "today_class_ended": snap.get("today_class_ended", False),
        }
    )


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def teacher_student_analytics(request, student_id):
    """
    Teacher view of one student, scoped server-side:
    - Teacher must share a group with the student.
    - Only the teacher's own subject(s) data is returned.
    Admins see everything.
    """
    from accounts.models import User
    from assessments.models import Exam
    from groups.models import GroupStudent, GroupTeacher

    user = request.user
    student = User.objects.filter(id=student_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)

    if user.is_admin_role:
        subject_ids = None  # all
    elif user.is_teacher:
        my_links = GroupTeacher.objects.filter(teacher=user)
        my_group_ids = set(my_links.values_list("group_id", flat=True))
        subject_ids = set(my_links.values_list("subject_id", flat=True))
        shared = GroupStudent.objects.filter(
            student=student, group_id__in=my_group_ids
        ).exists()
        if not shared:
            return Response(
                {"detail": "هذا الطالب ليس في مجموعاتك"}, status=403
            )
    else:
        return Response({"detail": "غير مصرح"}, status=403)

    exams = Exam.objects.filter(student=student, status__in=["finished", "auto_submitted"])
    if subject_ids is not None:
        exams = exams.filter(subject_id__in=subject_ids)

    exam_rows = []
    total_correct = total_wrong = 0
    for e in exams:
        c = e.answers.filter(is_correct=True).count()
        w = e.answers.filter(is_correct=False, skipped=False).count()
        total_correct += c
        total_wrong += w
        exam_rows.append(
            {
                "id": e.id,
                "title": e.title,
                "type": e.exam_type,
                "score_percent": e.score_percent,
                "correct": c,
                "wrong": w,
                "date": e.finished_at,
            }
        )

    return Response(
        {
            "student": {
                "id": student.id,
                "full_name": student.full_name,
                "phone": student.phone,
                "subscription_status": "active"
                if student.has_active_subscription
                else "expired",
                "last_login": student.last_login,
            },
            "totals": {
                "exams": len(exam_rows),
                "correct": total_correct,
                "wrong": total_wrong,
                "videos_watched": student.video_views.count(),
            },
            "exams": exam_rows,
        }
    )


def _marketing_payload(cfg):
    return {
        "seats_left": cfg.seats_left,
        "capacity": 10,
        "gtm_container_id": cfg.gtm_container_id or "",
    }


@api_view(["GET", "PATCH"])
@permission_classes([IsAdmin])
def marketing_seats(request):
    """Admin marketing settings: landing seats + Google Tag Manager id."""
    from core.models import normalize_gtm_container_id

    cfg = MarketingConfig.load()
    if request.method == "PATCH":
        if "seats_left" in request.data:
            raw = request.data.get("seats_left")
            try:
                cfg.seats_left = int(raw)
            except (TypeError, ValueError):
                return Response(
                    {"detail": "رقم من 0 إلى 10"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        if "gtm_container_id" in request.data:
            try:
                cfg.gtm_container_id = normalize_gtm_container_id(
                    request.data.get("gtm_container_id")
                )
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        cfg.save()
        cfg.refresh_from_db()
    return Response(_marketing_payload(cfg))


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def public_site_tracking(request):
    """Public tracking config for the SPA (GTM container id only)."""
    cfg = MarketingConfig.load()
    return Response(
        {
            "gtm_container_id": cfg.gtm_container_id or "",
        }
    )
