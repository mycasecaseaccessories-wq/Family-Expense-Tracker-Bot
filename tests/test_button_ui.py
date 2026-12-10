import unittest

from app.keyboards import main_menu
from app.button_ui import menu, plan_keyboard, callback_feature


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
from app.middleware import UserRateLimitMiddleware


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


class CallbackFeatureMappingTests(unittest.TestCase):
    def test_membership_gated_callbacks_are_mapped(self):
        cases = {
            "wallet:add": "wallets",
            "wallet:to:5": "wallets",
            "walletcurrency:MMK": "wallets",
            "txwallet:12": "wallets",
            "txwallet:none": "wallets",
            "debt:add": "debt",
            "debt:pay:3": "debt",
            "debtcurrency:THB": "debt",
            "recurring:add": "recurring",
            "recurring:toggle:4": "recurring",
            "reccurrency:MMK": "recurring",
            "recfreq:monthly": "recurring",
            "goal:add": "savings",
            "goal:contribute:2": "savings",
            "goalcurrency:MMK": "savings",
            "receipt:9": "receipts",
            "settings:monthly:on": "scheduled_reports",
            "report:analytics": "analytics",
            "report:range": "analytics",
            "report:export": "excel_export",
        }
        for callback_data, expected in cases.items():
            with self.subTest(callback_data=callback_data):
                self.assertEqual(callback_feature(callback_data), expected)

    def test_non_premium_callbacks_are_not_gated(self):
        for callback_data in ("nav:home", "plan:current", "report:dashboard", "category:add:expense"):
            with self.subTest(callback_data=callback_data):
                self.assertIsNone(callback_feature(callback_data))


class UserRateLimitTests(unittest.TestCase):
    def test_blocks_bursts_and_allows_after_window(self):
        limiter = UserRateLimitMiddleware(limit=2, window_seconds=10)
        self.assertTrue(limiter.allow(100, now=0))
        self.assertTrue(limiter.allow(100, now=1))
        self.assertFalse(limiter.allow(100, now=2))
        self.assertTrue(limiter.allow(100, now=11))

    def test_limits_are_isolated_per_user(self):
        limiter = UserRateLimitMiddleware(limit=1, window_seconds=10)
        self.assertTrue(limiter.allow(100, now=0))
        self.assertFalse(limiter.allow(100, now=1))
        self.assertTrue(limiter.allow(200, now=1))
