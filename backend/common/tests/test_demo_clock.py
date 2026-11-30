from django.test import SimpleTestCase
from django.utils import timezone

from config.demo_clock import freeze_today


class FreezeTodayTests(SimpleTestCase):
    def test_now_is_on_the_frozen_day_and_still_ticks(self):
        real_now = timezone.now
        try:
            freeze_today("2021-11-15")
            first = timezone.now()
            second = timezone.now()
        finally:
            timezone.now = real_now
        self.assertEqual(timezone.localtime(first).date().isoformat(), "2021-11-15")
        self.assertTrue(timezone.is_aware(first))
        self.assertGreater(second, first)
