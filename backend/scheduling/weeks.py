"""Saturday-start weeks in Asia/Riyadh."""

from datetime import datetime, timedelta

from core.time_rules import RIYADH, to_riyadh


def saturday_of(day):
    """Return the Saturday that opens the week containing `day`."""
    return day - timedelta(days=(day.weekday() - 5) % 7)


def parse_week(raw):
    """Accept a date or ISO string and snap it to that week's Saturday."""
    if raw is None or raw == "":
        local = to_riyadh(datetime.now(RIYADH))
        return saturday_of(local.date())
    if hasattr(raw, "year") and hasattr(raw, "month"):
        return saturday_of(raw)
    text = str(raw).strip()[:10]
    day = datetime.strptime(text, "%Y-%m-%d").date()
    return saturday_of(day)
