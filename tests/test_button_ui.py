import unittest

from app.keyboards import main_menu
from app.button_ui import menu, plan_keyboard


class ButtonFirstUITests(unittest.TestCase):
    def labels(self, keyboard):
        return {button.text for row in keyboard.keyboard for button in row}

    def test_reply_menu_exposes_core_sections(self):
        labels = self.labels(main_menu())
        for label in ("➕ အသုံးစရိတ်", "💰 ဝင်ငွေ", "📋 မှတ်တမ်း", "📈 Dashboard",
                      "🔎 Search", "👛 Wallets", "💳 Debt / Loan", "🔁 Recurring",
                      "🧾 Receipts", "🎯 Budget & Savings", "💎 Plans & Membership",
                      "⚙️ Settings", "🗂 Categories"):
            self.assertIn(label, labels)

    def test_button_router_menu_matches_main_menu_sections(self):
        labels = self.labels(menu())
        self.assertIn("💎 Plans & Membership", labels)
        self.assertIn("👛 Wallets", labels)
        self.assertIn("💳 Debt / Loan", labels)
        self.assertIn("🔎 Search", labels)

    def test_membership_keyboard_has_three_plans_and_purchase(self):
        callbacks = {
            button.callback_data
            for row in plan_keyboard().inline_keyboard
            for button in row
        }
        self.assertTrue({"plan:free", "plan:plus", "plan:lifetime",
                         "plan:current", "plan:buy:plus", "plan:buy:lifetime"}.issubset(callbacks))


if __name__ == "__main__":
    unittest.main()

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.plans import effective_plan, has_feature


class MembershipAccessTests(unittest.TestCase):
    def test_missing_entitlement_is_free(self):
        self.assertEqual(effective_plan(None), "free")
        self.assertFalse(has_feature(None, "wallets"))
        self.assertTrue(has_feature(None, "history"))

    def test_plus_and_lifetime_can_access_plus_features(self):
        plus = SimpleNamespace(plan="plus", expires_at=None)
        lifetime = SimpleNamespace(plan="lifetime", expires_at=None)
        self.assertTrue(has_feature(plus, "wallets"))
        self.assertTrue(has_feature(lifetime, "excel_export"))

    def test_expired_plus_reverts_to_free(self):
        expired = SimpleNamespace(
            plan="plus",
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        self.assertEqual(effective_plan(expired), "free")
        self.assertFalse(has_feature(expired, "recurring"))

    def test_unknown_plan_fails_closed(self):
        unknown = SimpleNamespace(plan="enterprise", expires_at=None)
        self.assertEqual(effective_plan(unknown), "free")
        self.assertFalse(has_feature(unknown, "debt"))
