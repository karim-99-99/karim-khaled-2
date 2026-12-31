"""Admin schedule locks. Empty groups means the lock applies to every group."""

from datetime import date, datetime, time

from scheduling.models import ScheduleLock


def parse_clock(value):
    raw = str(value or "").strip()
    if raw in ("24:00", "24:00:00"):
        return time(23, 59)
    if len(raw) == 5:
        raw = raw + ":00"
    return time.fromisoformat(raw)


def _overlaps(start_a, end_a, start_b, end_b):
    return start_a < end_b and end_a > start_b


def lock_covers_day(lock, day: date) -> bool:
    if lock.starts_on and day < lock.starts_on:
        return False
    if lock.ends_on and day > lock.ends_on:
        return False
    if lock.except_from and lock.except_to and lock.except_from <= day <= lock.except_to:
        return False
    return int(day.weekday()) in [int(x) for x in (lock.weekdays or [])]


def locks_for(day: date, start: time, end: time, group_id=None):
    matched = []
    for lock in ScheduleLock.objects.prefetch_related("groups"):
        if not lock_covers_day(lock, day):
            continue
        if not _overlaps(start, end, lock.start_time, lock.end_time):
            continue
        group_ids = list(lock.groups.values_list("id", flat=True))
        if group_id is None or not group_ids or int(group_id) in group_ids:
            matched.append(lock)
    return matched


def group_is_locked(group_id, day, start, end) -> bool:
    return bool(locks_for(day, start, end, group_id=group_id))


def teacher_slot_fully_locked(teacher, day, start, end) -> bool:
    """Only a lock on every group blocks the teacher. A group lock stays selectable."""
    for lock in locks_for(day, start, end, group_id=None):
        if not lock.groups.exists():
            return True
    return False


def closed_payload_for_teacher(teacher, week_start: date):
    from datetime import timedelta

    out = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        for lock in ScheduleLock.objects.prefetch_related("groups"):
            if not lock_covers_day(lock, day):
                continue
            if not teacher_slot_fully_locked(teacher, day, lock.start_time, lock.end_time):
                continue
            out.append(
                {
                    "weekday": day.weekday(),
                    "start_time": lock.start_time.isoformat(),
                    "end_time": lock.end_time.isoformat(),
                    "label": "مقفول، من الإدارة",
                }
            )
    return out
