"""Billing calendar. Stored times stay UTC; the billing day is Asia/Riyadh."""

from datetime import date

from django.conf import settings
from django.utils import timezone


def billing_today() -> date:
    """Today in the platform timezone. DEBUG may pin the day for season tests."""
    raw = (getattr(settings, "BILLING_SIMULATED_TODAY", "") or "").strip()
    if getattr(settings, "DEBUG", False) and raw:
        return date.fromisoformat(raw)
    return timezone.localdate()
