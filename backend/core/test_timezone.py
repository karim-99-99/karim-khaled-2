"""Critical #14 — platform timezone is Asia/Riyadh; naive admin times mean Saudi."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from core.time_rules import to_riyadh
from scheduling.serializers import SessionSerializer


class PlatformTimezoneTests(TestCase):
    def test_django_time_zone_is_riyadh(self):
        self.assertEqual(settings.TIME_ZONE, "Asia/Riyadh")
        self.assertTrue(settings.USE_TZ)

    def test_naive_session_start_interpreted_as_riyadh(self):
        field = SessionSerializer().fields["start_time"]
        parsed = field.to_internal_value("2026-12-08T18:17:00")
        self.assertTrue(timezone.is_aware(parsed))
        local = to_riyadh(parsed)
        self.assertEqual(local.hour, 18)
        self.assertEqual(local.minute, 17)
        self.assertEqual(
            parsed.astimezone(ZoneInfo("UTC")),
            datetime(2026, 12, 8, 15, 17, tzinfo=ZoneInfo("UTC")),
        )
