"""Lateness for a teacher and a student. Minutes are counted from the baseline."""

from __future__ import annotations

from datetime import timedelta


GRACE = timedelta(minutes=5)


def _minutes(later, earlier) -> int:
    return int((later - earlier).total_seconds() // 60)


def teacher_lateness(session) -> dict:
    joined = session.teacher_joined_zoom_at
    if joined is None:
        return {"recorded": False, "late": False, "minutes": 0, "label": "غير مسجّل"}
    minutes = _minutes(joined, session.start_time)
    if joined <= session.start_time + GRACE:
        return {"recorded": True, "late": False, "minutes": 0, "label": "في الموعد"}
    return {
        "recorded": True,
        "late": True,
        "minutes": minutes,
        "label": f"متأخر {minutes} دقائق",
    }


def student_lateness(session, joined_at) -> dict:
    if joined_at is None:
        return {"recorded": False, "late": False, "minutes": 0, "label": "غير مسجّل"}
    teacher_joined = session.teacher_joined_zoom_at
    if teacher_joined is None:
        return {"recorded": True, "late": False, "minutes": 0, "label": "دخل"}
    baseline = teacher_joined if teacher_joined > session.start_time else session.start_time
    minutes = _minutes(joined_at, baseline)
    if joined_at <= baseline + GRACE:
        return {"recorded": True, "late": False, "minutes": 0, "label": "في الموعد"}
    return {
        "recorded": True,
        "late": True,
        "minutes": minutes,
        "label": f"متأخر {minutes} دقائق",
    }
