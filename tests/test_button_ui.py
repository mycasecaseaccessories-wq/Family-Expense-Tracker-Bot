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
                         "plan:current", "plan:purchase"}.issubset(callbacks))


if __name__ == "__main__":
    unittest.main()
