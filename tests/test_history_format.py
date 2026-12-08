import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.history_format import build_history_view


class TransactionHistoryFormatTests(unittest.TestCase):
    def setUp(self):
        self.tz = ZoneInfo("Asia/Yangon")
        self.now = datetime(2026, 12, 8, 14, 40, tzinfo=self.tz)

    def item(self, ident, kind, category, amount, created_at, currency="MMK", note=""):
        return SimpleNamespace(
            id=ident, kind=kind, category=category, amount=Decimal(amount),
            currency=currency, created_at=created_at, note=note,
        )

    def test_groups_by_local_date_and_category_and_shows_time(self):
        rows = [
            self.item(16, "expense", "စားသောက်စရိတ်", "2000", datetime(2026, 12, 8, 8, 4, tzinfo=timezone.utc)),
            self.item(15, "expense", "စားသောက်စရိတ်", "6000", datetime(2026, 12, 8, 7, 15, tzinfo=timezone.utc)),
            self.item(14, "income", "လစာ", "50000", datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)),
        ]
        body, buttons = build_history_view(rows, self.tz, self.now)
        self.assertIn("ဒီနေ့ · 08 Dec 2026", body)
        self.assertIn("မနေ့က · 07 Dec 2026", body)
        self.assertIn("🍜 စားသောက်စရိတ် · 8,000.00 MMK", body)
        self.assertIn("02:34 PM · #16 · 2,000.00", body)
        self.assertIn("💰 ဝင်ငွေ: 50,000.00 MMK", body)
        self.assertNotIn("\\n", body)
        self.assertEqual([row[1] for row in buttons], [16, 15, 14])

    def test_handles_empty_records(self):
        body, buttons = build_history_view([], self.tz, self.now)
        self.assertEqual(body, "📋 မှတ်တမ်း မရှိသေးပါ။")
        self.assertEqual(buttons, [])


if __name__ == "__main__":
    unittest.main()
