"""Student daily-tasks page payload (Task 20 / Page 12)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.utils import timezone

from core.time_rules import (
    group_sessions_qs,
    session_ended,
    student_group_ids,
    to_riyadh,
)

RIYADH = ZoneInfo("Asia/Riyadh")
_AR_WEEKDAYS = (
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
)
_AR_MONTHS = (
    "",
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)


def _fmt_day(d: date) -> str:
    # Python: Mon=0 … map to Arabic weekday for that date in Riyadh sense
    wd = _AR_WEEKDAYS[d.weekday()]
    return f"{wd} · {d.day} {_AR_MONTHS[d.month]}"


def _week_start_saturday(day: date) -> date:
    # Saturday=5 in Python weekday
    delta = (day.weekday() - 5) % 7
    return day - timedelta(days=delta)


def _question_ids_for_task(item: dict) -> list[int]:
    return _question_id_map([item]).get(item.get("id"), [])


def _question_id_map(items: list[dict]) -> dict:
    """One query per kind.

    Collection tasks (required change #1): easy+medium with gold tier only
    (bronze/silver/hard never count toward completion).
    """
    from assessments.models import CollectionQuestion, HomeworkQuestion

    out = {}
    hw_ids = [
        item.get("homework_sub_lesson_id")
        for item in items
        if item.get("type") == "homework" and item.get("homework_sub_lesson_id")
    ]
    hw_map = {}
    if hw_ids:
        for qid, sid in HomeworkQuestion.objects.filter(
            homework_sub_lesson_id__in=hw_ids,
            needs_review=False,
        ).values_list("id", "homework_sub_lesson_id"):
            hw_map.setdefault(sid, []).append(qid)

    lesson_ids = [
        item.get("collection_lesson_id")
        for item in items
        if item.get("type") == "collection" and item.get("collection_lesson_id")
    ]
    by_lesson_sub = {}
    if lesson_ids:
        for qid, lid, sid in CollectionQuestion.objects.filter(
            lesson_id__in=lesson_ids,
            needs_review=False,
            difficulty__in=[
                CollectionQuestion.Difficulty.EASY,
                CollectionQuestion.Difficulty.MEDIUM,
            ],
            teacher_tier=CollectionQuestion.TeacherTier.GOLD,
        ).values_list("id", "lesson_id", "sub_lesson_id"):
            by_lesson_sub.setdefault((lid, sid), []).append(qid)

    for item in items:
        if item.get("type") == "homework":
            out[item.get("id")] = hw_map.get(item.get("homework_sub_lesson_id"), [])
            continue
        lid = item.get("collection_lesson_id")
        sid = item.get("collection_sub_lesson_id")
        if sid:
            out[item.get("id")] = list(by_lesson_sub.get((lid, sid), []))
            continue
        ids = []
        for (lesson_id, _sub_id), qids in by_lesson_sub.items():
            if lesson_id == lid:
                ids.extend(qids)
        out[item.get("id")] = ids
    return out


def _answered_map(student_id: int, question_ids=None) -> dict[tuple[str, int], datetime]:
    from assessments.models import ExamAnswer, StudentPracticeAnswer

    if question_ids is not None:
        question_ids = list({int(x) for x in question_ids})
        if not question_ids:
            return {}

    out = {}
    practice = StudentPracticeAnswer.objects.filter(student_id=student_id)
    if question_ids is not None:
        practice = practice.filter(question_id__in=question_ids)
    for row in practice.only(
        "kind", "question_id", "answered_at"
    ):
        out[(row.kind, row.question_id)] = row.answered_at
    # Solving the question inside an exam counts too — the practice row was
    # only written for collection exams, so a finished gold/easy set stayed open.
    exam_answers = ExamAnswer.objects.filter(exam__student_id=student_id).exclude(
        selected_answer=""
    ).exclude(selected_answer__isnull=True)
    if question_ids is not None:
        exam_answers = exam_answers.filter(question_id__in=question_ids)
    for qid, answered_at in exam_answers.values_list("question_id", "answered_at"):
        key = (StudentPracticeAnswer.Kind.COLLECTION, qid)
        when = answered_at or timezone.now()
        prev = out.get(key)
        if prev is None or when > prev:
            out[key] = when
    return out


def enrich_task_completion(item: dict, answered: dict, deadline: datetime | None, qids=None):
    """Mutate item with is_done / completed_at / on_time / answered_count."""
    kind = item["type"]
    if qids is None:
        qids = _question_ids_for_task(item)
    item["question_ids"] = qids
    item["question_count"] = len(qids)
    if not qids:
        item["is_done"] = False
        item["answered_count"] = 0
        item["completed_at"] = None
        item["on_time"] = False
        return item

    times = []
    for qid in qids:
        t = answered.get((kind, qid))
        if t is None:
            item["is_done"] = False
            item["answered_count"] = sum(
                1 for q in qids if answered.get((kind, q)) is not None
            )
            item["completed_at"] = None
            item["on_time"] = False
            return item
        times.append(t)

    completed_at = max(times)
    item["is_done"] = True
    item["answered_count"] = len(qids)
    item["completed_at"] = completed_at.isoformat()
    item["on_time"] = bool(deadline is None or completed_at <= deadline)
    return item


def next_class_deadline(session):
    """On-time cutoff = start of the next session for the same group (brief Page 12)."""
    nxt = (
        group_sessions_qs([session.group_id])
        .filter(start_time__gt=session.start_time)
        .order_by("start_time")
        .first()
    )
    return nxt.start_time if nxt else None


def _session_tasks_raw(session, foundation_index, now):
    from core.time_rules import _tasks_payload_for_ended_session

    raw = _tasks_payload_for_ended_session(
        session, foundation_index=foundation_index or 0, now=now
    )
    return raw, next_class_deadline(session)


def _finish_tasks(raw, answered, deadline, qmap):
    out = []
    deadline_iso = deadline.isoformat() if deadline is not None else None
    for item in raw:
        enrich_task_completion(
            item, answered, deadline, qids=qmap.get(item.get("id"), [])
        )
        item["deadline"] = deadline_iso
        item["href"] = _task_href(item)
        out.append(item)
    return out


def _tasks_for_ended_session(session, foundation_index, now, answered):
    raw, deadline = _session_tasks_raw(session, foundation_index, now)
    return _finish_tasks(raw, answered, deadline, _question_id_map(raw)), deadline


def _task_href(item: dict) -> str:
    if item["type"] == "homework":
        return f"/lessons/{item['lesson_id']}?hw={item['homework_sub_lesson_id']}"
    if item.get("collection_sub_lesson_id"):
        base = (
            f"/courses/{item['subject_id']}/collections/"
            f"{item['collection_lesson_id']}/sub/{item['collection_sub_lesson_id']}"
        )
    else:
        base = f"/courses/{item['subject_id']}/collections/{item['collection_lesson_id']}"
    # Task slice: easy+medium gold (required change #1 / QA).
    return f"{base}?levels=easy,medium&tiers=gold"


def _mark_upcoming_sessions(user, days_map, today, now):
    """Future class days stay visible on the week strip as «حصة»."""
    group_ids = student_group_ids(user)
    if not group_ids:
        return
    sessions = (
        group_sessions_qs(group_ids)
        .select_related("subject")
        .order_by("start_time", "id")
    )
    for session in sessions:
        if session_ended(session, now):
            continue
        local = to_riyadh(session.start_time)
        if local is None or local.date() < today:
            continue
        bucket = days_map.setdefault(
            local.date(),
            {
                "date": local.date().isoformat(),
                "sessions": [],
                "tasks": [],
                "subject_ids": [],
                "subject_names": [],
            },
        )
        bucket["upcoming"] = True
        if session.id not in bucket["sessions"]:
            bucket["sessions"].append(session.id)
        if session.subject_id and session.subject_id not in bucket["subject_ids"]:
            bucket["subject_ids"].append(session.subject_id)
            bucket["subject_names"].append(session.subject.name if session.subject_id else "")


def _build_ended_sessions(user, now):
    group_ids = student_group_ids(user)
    if not group_ids:
        return []
    sessions = list(
        group_sessions_qs(group_ids)
        .select_related("subject", "group", "lesson")
        .order_by("start_time", "id")
    )
    foundation_idx = {}
    ended = []
    for s in sessions:
        key = (s.group_id, s.subject_id)
        if getattr(s, "session_type", "foundation") == "foundation":
            idx = foundation_idx.get(key, 0)
            foundation_idx[key] = idx + 1
        else:
            idx = None
        if session_ended(s, now):
            ended.append((s, idx))
    return ended


def _day_bucket(ended_sessions, answered, now, student_id=None):
    """Map Riyadh date → {sessions, tasks, subjects}."""
    staged = []
    all_raw = []
    for s, idx in ended_sessions:
        # The class day is the Riyadh date it STARTS, even if it ends after midnight.
        local = to_riyadh(s.start_time)
        if local is None:
            continue
        raw, deadline = _session_tasks_raw(s, idx, now)
        staged.append((s, local.date(), raw, deadline))
        all_raw.extend(raw)
    qmap = _question_id_map(all_raw)
    if student_id is not None:
        needed = [qid for ids in qmap.values() for qid in ids]
        answered = _answered_map(student_id, needed)

    days = {}
    for s, d, raw, deadline in staged:
        bucket = days.setdefault(
            d,
            {
                "date": d.isoformat(),
                "sessions": [],
                "tasks": [],
                "subject_ids": [],
                "subject_names": [],
            },
        )
        bucket["sessions"].append(s.id)
        bucket["tasks"].extend(_finish_tasks(raw, answered, deadline, qmap))
        if s.subject_id and s.subject_id not in bucket["subject_ids"]:
            bucket["subject_ids"].append(s.subject_id)
            bucket["subject_names"].append(s.subject.name if s.subject_id else "")
    return days


def _coerce_deadline(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            return timezone.make_aware(value, dt_timezone.utc)
        return value
    if isinstance(value, str):
        from django.utils.dateparse import parse_datetime

        parsed = parse_datetime(value)
        if parsed is None:
            return None
        if timezone.is_naive(parsed):
            return timezone.make_aware(parsed, dt_timezone.utc)
        return parsed
    return None


def _tasks_window_open(tasks, *, now) -> bool:
    """True while any unfinished task is still before its next-class start.

    No next-class deadline → window is not kept open by calendar alone
    (past days without a scheduled next class become late as before).
    """
    if now is None:
        return False
    for t in tasks:
        if t.get("is_done"):
            continue
        deadline = _coerce_deadline(t.get("deadline"))
        if deadline is not None and now < deadline:
            return True
    return False


def _day_status(bucket, *, is_today: bool, now=None):
    tasks = bucket.get("tasks") or []
    total = len(tasks)
    if total == 0:
        return "empty", 0, 0
    done = sum(1 for t in tasks if t.get("is_done"))
    on_time_all = all(t.get("is_done") and t.get("on_time") for t in tasks)
    # Calendar "today" OR still before the next class → available (not late yet).
    if is_today or _tasks_window_open(tasks, now=now):
        return "today", done, total
    if done == 0:
        return "late", done, total
    if done == total and on_time_all:
        return "complete", done, total
    # finished all but some late, or partial
    if done == total:
        return "partial", done, total
    return "partial", done, total


def _streak(days_map: dict, today: date, now=None) -> int:
    """Consecutive on-time-complete days ending at yesterday (or today if complete)."""
    streak = 0
    cursor = today
    # If today is complete on-time, start from today; else from yesterday
    today_b = days_map.get(today)
    if today_b:
        st, done, total = _day_status(today_b, is_today=False, now=now)
        if st == "complete":
            pass  # count today
        else:
            cursor = today - timedelta(days=1)
    else:
        cursor = today - timedelta(days=1)

    # Walk backward up to 120 days
    for _ in range(120):
        b = days_map.get(cursor)
        if b is None or not b.get("tasks"):
            # no class / no tasks → skip without breaking
            cursor -= timedelta(days=1)
            continue
        st, done, total = _day_status(b, is_today=False, now=now)
        if st == "today":
            # Next class has not started yet — day is still open, skip.
            cursor -= timedelta(days=1)
            continue
        if st == "complete":
            streak += 1
            cursor -= timedelta(days=1)
            continue
        break
    return streak


def _test_student_tasks(user, now, today):
    from catalog.models import Lesson, Subject

    tasks = []
    subject_names = []
    subject_ids = []
    answered = _answered_map(user.id)
    for subject in Subject.objects.order_by("order", "id"):
        lesson = Lesson.objects.filter(subject=subject, is_archived=False).order_by("-order_number", "-id").first()
        if lesson is None:
            continue
        subject_names.append(subject.name)
        subject_ids.append(subject.id)
        item = {
            "id": f"test-col-{lesson.id}",
            "type": "collection",
            "title": lesson.title,
            "question_count": 0,
            "subject_id": subject.id,
            "subject_name": subject.name,
            "lesson_id": lesson.id,
            "lesson_title": lesson.title,
            "collection_lesson_id": lesson.id,
            "collection_sub_lesson_id": None,
            "is_current_daily": True,
        }
        item["href"] = _task_href(item)
        qids = _question_id_map([item]).get(item["id"], [])
        item["question_count"] = len(qids)
        enrich_task_completion(item, answered, None, qids=qids)
        tasks.append(item)
    return {
        "today": today.isoformat(),
        "tasks": tasks,
        "subject_names": subject_names,
        "subject_ids": subject_ids,
        "today_class_ended": True,
        "days_map": {},
        "ended": [],
    }


def current_daily_tasks_for_student(user, *, now=None) -> dict:
    """
    «مهام اليوم» for home + daily-tasks page (Critical #17).

    After today's class ends (even with zero linked tasks), do NOT keep
    showing yesterday's collections. Before today's class, keep the last
    still-open day until the next class starts.
    """
    now = now or timezone.now()
    today = to_riyadh(now).date()
    if getattr(user, "is_test_student", False):
        return _test_student_tasks(user, now, today)
    ended = _build_ended_sessions(user, now)
    days_map = _day_bucket(ended, {}, now, student_id=user.id)
    today_bucket = days_map.get(today) or {
        "tasks": [],
        "subject_names": [],
        "subject_ids": [],
        "sessions": [],
    }
    today_tasks = list(today_bucket.get("tasks") or [])
    sourced_from_prior = False
    # Before today's class: keep showing the last open day's tasks.
    if not today_tasks and not (today_bucket.get("sessions") or []):
        for d in sorted(days_map.keys(), reverse=True):
            if d >= today:
                continue
            b = days_map[d]
            st, _done, tot = _day_status(b, is_today=False, now=now)
            if tot and st == "today":
                today_bucket = b
                today_tasks = list(b.get("tasks") or [])
                sourced_from_prior = True
                break
    for item in today_tasks:
        item["is_current_daily"] = True
    today_class_ended = bool(today_bucket.get("sessions")) and not sourced_from_prior
    if not today_class_ended:
        # Any ended session whose Riyadh start date is today.
        for s, _idx in ended:
            local = to_riyadh(s.start_time)
            if local is not None and local.date() == today:
                today_class_ended = True
                break
    return {
        "today": today.isoformat(),
        "tasks": today_tasks,
        "subject_names": list(today_bucket.get("subject_names") or []),
        "subject_ids": list(today_bucket.get("subject_ids") or []),
        "today_class_ended": today_class_ended,
        "days_map": days_map,
        "ended": ended,
    }


def build_daily_tasks_page(user, *, now=None, past_limit=7, past_offset=0):
    from core.plans import assert_gold_feature, is_gold_student, is_silver_student

    now = now or timezone.now()
    if is_silver_student(user) or not is_gold_student(user):
        assert_gold_feature(user, "المهام اليومية")

    current = current_daily_tasks_for_student(user, now=now)
    days_map = current["days_map"]
    today = to_riyadh(now).date()
    today_tasks = current["tasks"]
    today_done = sum(1 for t in today_tasks if t.get("is_done"))
    today_total = len(today_tasks)
    _mark_upcoming_sessions(user, days_map, today, now)
    week_start = _week_start_saturday(today)
    week_days = []
    week_done = 0
    week_total = 0
    for i in range(7):
        d = week_start + timedelta(days=i)
        b = days_map.get(d) or {
            "date": d.isoformat(),
            "tasks": [],
            "subject_ids": [],
            "subject_names": [],
        }
        is_today = d == today
        status, done, total = _day_status(b, is_today=is_today, now=now)
        if is_today and today_total:
            done = today_done
            total = today_total
            status = "today"
        upcoming = d > today and bool(b.get("sessions") or b.get("upcoming"))
        if total:
            week_done += done
            week_total += total
        week_days.append(
            {
                "date": d.isoformat(),
                "day": d.day,
                "weekday": _AR_WEEKDAYS[d.weekday()],
                "is_today": is_today,
                "status": status if total or is_today else ("class" if upcoming else "empty"),
                "done": done,
                "total": total,
                "has_class": upcoming or bool(b.get("sessions")),
                "pct": int(round(100 * done / total)) if total else 0,
                "subject_ids": b.get("subject_ids") or [],
                "subject_names": b.get("subject_names") or [],
                "tasks": b.get("tasks") or [],
                "label": _fmt_day(d),
            }
        )

    subject_today = " · ".join(current.get("subject_names") or []) or ""

    # Past days (before today), most recent first
    past_dates = sorted(
        (d for d in days_map.keys() if d < today), reverse=True
    )
    slice_dates = past_dates[past_offset : past_offset + past_limit]
    past = []
    for d in slice_dates:
        b = days_map[d]
        status, done, total = _day_status(b, is_today=False, now=now)
        past.append(
            {
                "date": d.isoformat(),
                "day": d.day,
                "weekday": _AR_WEEKDAYS[d.weekday()],
                "label": _fmt_day(d),
                "status": status,
                "done": done,
                "total": total,
                "pct": int(round(100 * done / total)) if total else 0,
                "subject_ids": b.get("subject_ids") or [],
                "subject_names": b.get("subject_names") or [],
                "tasks": b.get("tasks") or [],
            }
        )

    streak = _streak(days_map, today, now=now)
    week_pct = int(round(100 * week_done / week_total)) if week_total else 0

    remaining = today_total - today_done
    if today_total == 0:
        message = "لا مهام اليوم — ستظهر بعد حصتك القادمة"
    elif remaining == 0:
        message = "أتممت مهام اليوم 🎉"
    else:
        subj = subject_today or "اليوم"
        message = f"مادة اليوم {subj} · تبقّى لك {remaining} مهام — أكمل وحافظ على سلسلتك 💪"

    return {
        "today": today.isoformat(),
        "today_label": _fmt_day(today),
        "message": message,
        "subject_today": subject_today,
        "today_done": today_done,
        "today_total": today_total,
        "today_tasks": today_tasks,
        "streak": streak,
        "week_done": week_done,
        "week_total": week_total,
        "week_pct": week_pct,
        "week": week_days,
        "past": past,
        "past_has_more": past_offset + past_limit < len(past_dates),
        "past_offset": past_offset,
    }
