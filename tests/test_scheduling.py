import unittest
from datetime import datetime, timezone

from app.scheduling import next_run_at


class RecurringScheduleDateTests(unittest.TestCase):
    def test_daily_interval(self):
        start = datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(next_run_at("daily", start), datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc))

    def test_weekly_interval(self):
        start = datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(next_run_at("weekly", start), datetime(2026, 12, 12, 9, 30, tzinfo=timezone.utc))

    def test_monthly_clamps_end_of_month(self):
        start = datetime(2026, 1, 31, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(next_run_at("monthly", start), datetime(2026, 2, 28, 9, 30, tzinfo=timezone.utc))

    def test_monthly_leap_year(self):
        start = datetime(2028, 1, 31, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(next_run_at("monthly", start), datetime(2028, 2, 29, 9, 30, tzinfo=timezone.utc))

    def test_unsupported_frequency(self):
        with self.assertRaises(ValueError):
            next_run_at("yearly", datetime(2026, 1, 1, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
