import unittest

from app.keyboards import (
    category_keyboard,
    confirm_transaction_keyboard,
    currency_keyboard,
    flow_keyboard,
    main_menu,
)


class KeyboardTests(unittest.TestCase):
    def test_flow_keyboard_has_cancel(self):
        keyboard = flow_keyboard()
        self.assertEqual(keyboard.keyboard[0][0].text, "❌ Cancel")

    def test_currency_keyboard_has_supported_currencies_and_cancel(self):
        keyboard = currency_keyboard()
        labels = [button.text for row in keyboard.keyboard for button in row]
        self.assertIn("MMK", labels)
        self.assertIn("THB", labels)
        self.assertIn("❌ Cancel", labels)

    def test_category_keyboard_deduplicates_categories(self):
        keyboard = category_keyboard(["Food", "Food", "Transport"])
        labels = [button.text for row in keyboard.keyboard for button in row]
        self.assertEqual(labels.count("Food"), 1)
        self.assertIn("Transport", labels)
        self.assertIn("❌ Cancel", labels)

    def test_confirmation_keyboard_has_confirm_and_cancel_callbacks(self):
        keyboard = confirm_transaction_keyboard()
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertEqual(callbacks, ["tx:confirm", "tx:cancel"])

    def test_main_menu_has_dashboard(self):
        keyboard = main_menu()
        labels = [button.text for row in keyboard.keyboard for button in row]
        self.assertIn("📈 Dashboard", labels)


if __name__ == "__main__":
    unittest.main()
