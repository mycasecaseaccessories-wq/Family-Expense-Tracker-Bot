from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

def main_menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="➕ အသုံးစရိတ်"), KeyboardButton(text="💰 ဝင်ငွေ")],
        [KeyboardButton(text="📅 ဒီနေ့စာရင်း"), KeyboardButton(text="🗓 လစဉ်စာရင်း")],
        [KeyboardButton(text="📋 မှတ်တမ်း"), KeyboardButton(text="📈 Dashboard")],
        [KeyboardButton(text="📊 Reports"), KeyboardButton(text="🔎 Search")],
        [KeyboardButton(text="👛 Wallets"), KeyboardButton(text="💳 Debt / Loan")],
        [KeyboardButton(text="🔁 Recurring"), KeyboardButton(text="🧾 Receipts")],
        [KeyboardButton(text="🎯 Budget & Savings"), KeyboardButton(text="💎 Plans & Membership")],
        [KeyboardButton(text="⚙️ Settings"), KeyboardButton(text="🗂 Categories")],
    ], resize_keyboard=True, input_field_placeholder="Menu မှ ရွေးချယ်ပါ…")

def flow_keyboard():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="❌ Cancel")]], resize_keyboard=True,
        input_field_placeholder="အချက်အလက်ထည့်ပါ သို့မဟုတ် Cancel နှိပ်ပါ…")

def currency_keyboard():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="MMK"), KeyboardButton(text="THB")],
        [KeyboardButton(text="❌ Cancel")],
    ], resize_keyboard=True, input_field_placeholder="ငွေကြေးရွေးပါ…")

def category_keyboard(categories):
    rows = []
    names = list(dict.fromkeys(categories))
    for index in range(0, len(names), 2):
        rows.append([KeyboardButton(text=name) for name in names[index:index + 2]])
    rows.append([KeyboardButton(text="❌ Cancel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True,
        input_field_placeholder="Category ရွေးပါ သို့မဟုတ် အသစ်ရိုက်ပါ…")

def confirm_transaction_keyboard():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ သိမ်းမယ်", callback_data="tx:confirm"),
        InlineKeyboardButton(text="❌ မသိမ်းတော့ပါ", callback_data="tx:cancel"),
    ]])
