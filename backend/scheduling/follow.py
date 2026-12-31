"""Admin follow-up of live classes: who attended and when they entered."""

from __future__ import annotations

from django.db.models import Avg, Q
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.models import User
from accounts.parent_telegram import send_telegram_message
from core.permissions import IsAdmin
from core.time_rules import to_riyadh
from groups.models import GroupStudent
from scheduling.lateness import student_lateness, teacher_lateness
from scheduling.models import ClassRating, Session, SessionAttendance, StudentClassRating


def _clock(dt):
    local = to_riyadh(dt)
    if local is None:
        return "غير مسجّل"
    hour = local.hour % 12 or 12
    suffix = "ص" if local.hour < 12 else "م"
    return f"{hour}:{local.minute:02d} {suffix}"


def _session_row(session):
    roster = list(
        GroupStudent.objects.filter(group_id=session.group_id).values_list("student_id", flat=True)
    ) if session.group_id else []
    marks = {
        row.student_id: row
        for row in SessionAttendance.objects.filter(session=session)
    }
    present = 0
    student_late = False
    absent = False
    for student_id in roster:
        mark = marks.get(student_id)
        joined = mark.joined_at if mark else None
        if mark and mark.status == SessionAttendance.Status.PRESENT:
            present += 1
        else:
            absent = True
        if student_lateness(session, joined)["late"]:
            student_late = True
    rating = ClassRating.objects.filter(session=session, status=ClassRating.Status.SAVED).first()
    avg = None
    if rating:
        avg = StudentClassRating.objects.filter(class_rating=rating, stars__gt=0).aggregate(v=Avg("stars"))["v"]
    teacher = teacher_lateness(session)
    ended = session.compute_status() == Session.Status.DONE
    return {
        "id": session.id,
        "subject": session.subject.name if session.subject_id else "",
        "lesson": session.lesson.title if session.lesson_id else (session.display_title or ""),
        "group_id": session.group_id,
        "group": session.group.name if session.group_id else "",
        "teacher_id": session.teacher_id,
        "teacher": session.teacher.full_name if session.teacher_id else (session.teacher_name or ""),
        "start_time": session.start_time.isoformat(),
        "teacher_joined_at": session.teacher_joined_zoom_at.isoformat() if session.teacher_joined_zoom_at else None,
        "teacher_joined_label": _clock(session.teacher_joined_zoom_at),
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "ended_label": _clock(session.ended_at),
        "present": present,
        "roster": len(roster),
        "rating_avg": round(avg, 1) if avg is not None else None,
        "rated": bool(rating),
        "unrated": ended and not rating,
        "teacher_late": teacher["late"],
        "teacher_lateness": teacher["label"],
        "student_late": student_late,
        "has_absence": absent and ended,
    }


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_follow_list(request):
    qs = Session.objects.select_related("subject", "lesson", "group", "teacher").order_by("-start_time", "-id")
    group_id = request.query_params.get("group")
    teacher_id = request.query_params.get("teacher")
    if group_id:
        qs = qs.filter(group_id=group_id)
    if teacher_id:
        qs = qs.filter(teacher_id=teacher_id)
    day = parse_date(request.query_params.get("day") or "")
    if day:
        qs = qs.filter(start_time__date=day)
    rows = [_session_row(session) for session in qs]
    flag = request.query_params.get("flag") or ""
    if flag == "unrated":
        rows = [row for row in rows if row["unrated"]]
    elif flag == "teacher_late":
        rows = [row for row in rows if row["teacher_late"]]
    elif flag == "student_late":
        rows = [row for row in rows if row["student_late"]]
    elif flag == "absent":
        rows = [row for row in rows if row["has_absence"]]
    try:
        page = max(int(request.query_params.get("page") or 1), 1)
    except ValueError:
        page = 1
    size = 20
    start = (page - 1) * size
    return Response({"count": len(rows), "page": page, "results": rows[start:start + size]})


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_follow_detail(request, session_id):
    session = Session.objects.select_related("subject", "lesson", "group", "teacher").filter(id=session_id).first()
    if not session:
        return Response({"detail": "الحصة غير موجودة"}, status=404)
    marks = {row.student_id: row for row in SessionAttendance.objects.filter(session=session)}
    rating = ClassRating.objects.filter(session=session).first()
    stars = {}
    if rating:
        stars = {row.student_id: row.stars for row in rating.student_rows.all()}
    students = []
    links = GroupStudent.objects.filter(group_id=session.group_id).select_related("student").order_by("student__full_name") if session.group_id else []
    for link in links:
        mark = marks.get(link.student_id)
        joined = mark.joined_at if mark else None
        late = student_lateness(session, joined)
        if joined is None:
            state = "غائب" if session.compute_status() == Session.Status.DONE else "لم يدخل"
        else:
            state = late["label"]
        students.append({
            "id": link.student_id,
            "full_name": link.student.full_name,
            "joined_at": joined.isoformat() if joined else None,
            "joined_label": _clock(joined),
            "first_joined_at": joined.isoformat() if joined else None,
            "state": state,
            "stars": stars.get(link.student_id) or 0,
            "changed_by": mark.marked_by_id if mark and mark.status_source == SessionAttendance.StatusSource.TEACHER else None,
        })
    payload = _session_row(session)
    payload["students"] = students
    return Response(payload)


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_follow_student(request, student_id):
    student = User.objects.filter(id=student_id, role=User.Role.STUDENT).first()
    if not student:
        return Response({"detail": "الطالب غير موجود"}, status=404)
    group_ids = GroupStudent.objects.filter(student=student).values_list("group_id", flat=True)
    sessions = Session.objects.filter(group_id__in=group_ids).select_related("subject", "lesson", "group", "teacher").order_by("-start_time")
    rows = []
    for session in sessions:
        mark = SessionAttendance.objects.filter(session=session, student=student).first()
        joined = mark.joined_at if mark else None
        late = student_lateness(session, joined)
        rows.append({
            "session_id": session.id,
            "subject": session.subject.name if session.subject_id else "",
            "lesson": session.lesson.title if session.lesson_id else "",
            "start_time": session.start_time.isoformat(),
            "joined_label": _clock(joined),
            "state": late["label"] if joined else ("غائب" if session.compute_status() == Session.Status.DONE else "لم يدخل"),
        })
    return Response({"id": student.id, "full_name": student.full_name, "sessions": rows})


@api_view(["POST"])
@permission_classes([IsAdmin])
def admin_follow_remind(request, session_id):
    session = Session.objects.select_related("teacher").filter(id=session_id).first()
    if not session:
        return Response({"detail": "الحصة غير موجودة"}, status=404)
    if session.compute_status() != Session.Status.DONE:
        return Response({"detail": "الحصة لسه ما خلصتش"}, status=400)
    if ClassRating.objects.filter(session=session, status=ClassRating.Status.SAVED).exists():
        return Response({"detail": "الحصة متقيّمة"}, status=400)
    teacher = session.teacher
    if not teacher or not teacher.telegram_id:
        return Response({"detail": "المدرس مش مربوط بتليجرام"}, status=400)
    sent = send_telegram_message(teacher.telegram_id, "الحصة خلصت ولسه ما اتقيّمتش. قيّمها من صفحة التقييم.")
    if not sent:
        return Response({"detail": "التذكير ما اتبعتش"}, status=502)
    return Response({"status": "sent"})
