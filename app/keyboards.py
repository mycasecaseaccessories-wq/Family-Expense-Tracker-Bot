from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ အသုံးစရိတ်"), KeyboardButton(text="💰 ဝင်ငွေ")],
            [KeyboardButton(text="📅 ဒီနေ့စာရင်း"), KeyboardButton(text="🗓 လစဉ်စာရင်း")],
            [KeyboardButton(text="📋 မှတ်တမ်း"), KeyboardButton(text="📊 Excel ထုတ်ရန်")],
        ],
        resize_keyboard=True,
        input_field_placeholder="လုပ်ဆောင်ချက် ရွေးပါ…",
    )

def flow_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Cancel")]],
        resize_keyboard=True,
        input_field_placeholder="အချက်အလက်ထည့်ပါ သို့မဟုတ် Cancel နှိပ်ပါ…",
    )
