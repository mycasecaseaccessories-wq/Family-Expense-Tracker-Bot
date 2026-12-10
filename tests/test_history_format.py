import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.history_format import build_history_page


class TransactionHistoryFormatTests(unittest.TestCase):
    def setUp(self):
        self.tz = ZoneInfo("Asia/Yangon")

    def item(self, ident, kind="expense", category="စားသောက်စရိတ်", amount="2000",
             created_at=None, currency="MMK", note=""):
        return SimpleNamespace(
            id=ident, kind=kind, category=category, amount=Decimal(amount),
            currency=currency, created_at=created_at or datetime(
                2026, 12, 10, 8, 4, tzinfo=timezone.utc
            ), note=note,
        )

    def test_shows_at_most_five_items_and_page_metadata(self):
        rows = [self.item(i) for i in range(10, 5, -1)]
        body, buttons, page, pages = build_history_page(rows, self.tz, 0, 12)
        self.assertEqual(len(buttons), 5)
        self.assertEqual(page, 0)
        self.assertEqual(pages, 3)
        self.assertIn("စာမျက်နှာ 1 / 3", body)
        self.assertIn("#10", body)
        self.assertIn("#6", body)
        self.assertNotIn("#5", body)

    def test_clamps_page_to_last_available_page(self):
        rows = [self.item(2), self.item(1)]
        body, buttons, page, pages = build_history_page(rows, self.tz, 99, 12)
        self.assertEqual(page, 2)
        self.assertEqual(pages, 3)
        self.assertIn("စာမျက်နှာ 3 / 3", body)

    def test_formats_local_date_time_and_note(self):
        row = self.item(
            16, created_at=datetime(2026, 12, 8, 8, 4, tzinfo=timezone.utc),
            note="Lunch",
        )
        body, buttons, _, _ = build_history_page([row], self.tz, 0, 1)
        self.assertIn("08 Dec 02:34 PM", body)
        self.assertIn("မှတ်ချက်: Lunch", body)
        self.assertEqual(buttons, [("#16 · 2,000 MMK", 16)])

    def test_handles_empty_records(self):
        body, buttons, page, pages = build_history_page([], self.tz, 0, 0)
        self.assertEqual(body, "📋 မှတ်တမ်း မရှိသေးပါ။")
        self.assertEqual(buttons, [])
        self.assertEqual((page, pages), (0, 1))


if __name__ == "__main__":
    unittest.main()
