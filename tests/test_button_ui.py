from app.keyboards import main_menu


def test_main_menu_exposes_button_first_sections():
    labels = {
        button.text
        for row in main_menu().keyboard
        for button in row
    }
    assert "💎 Plans & Membership" in labels
    assert "👛 Wallets" in labels
    assert "💳 Debt / Loan" in labels
    assert "🔁 Recurring" in labels
    assert "🧾 Receipts" in labels
    assert "⚙️ Settings" in labels
