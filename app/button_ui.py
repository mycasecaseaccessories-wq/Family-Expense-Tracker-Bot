from aiogram import F, Router
from aiogram.types import Message, CallbackQuery, KeyboardButton, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from app.extended_db import Wallet, Debt, RecurringSchedule, Entitlement, PlanPrice

router = Router()
router.message.filter(F.chat.type == "private")

def menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="➕ အသုံးစရိတ်"), KeyboardButton(text="💰 ဝင်ငွေ")],
        [KeyboardButton(text="📅 ဒီနေ့စာရင်း"), KeyboardButton(text="🗓 လစဉ်စာရင်း")],
        [KeyboardButton(text="📋 မှတ်တမ်း"), KeyboardButton(text="📊 Reports")],
        [KeyboardButton(text="👛 Wallets"), KeyboardButton(text="💳 Debt / Loan")],
        [KeyboardButton(text="🔁 Recurring"), KeyboardButton(text="🧾 Receipts")],
        [KeyboardButton(text="🎯 Budget & Savings"), KeyboardButton(text="🗂 Categories")],
        [KeyboardButton(text="💎 Plans & Membership"), KeyboardButton(text="⚙️ Settings")],
    ], resize_keyboard=True, input_field_placeholder="Menu မှ ရွေးချယ်ပါ…")

def back():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Main Menu", callback_data="nav:home")]])

def plan_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆓 Free Plan", callback_data="plan:free")],
        [InlineKeyboardButton(text="⭐ Plus Plan", callback_data="plan:plus")],
        [InlineKeyboardButton(text="👑 Lifetime Plan", callback_data="plan:lifetime")],
        [InlineKeyboardButton(text="📋 My Current Plan", callback_data="plan:current")],
        [InlineKeyboardButton(text="💳 Purchase Information", callback_data="plan:purchase")],
        [InlineKeyboardButton(text="⬅️ Main Menu", callback_data="nav:home")],
    ])

@router.message(F.text == "💎 Plans & Membership")
async def plans_menu(m: Message):
    await m.answer("💎 Membership Center\nPlan တစ်ခုကို ရွေးပြီး ပါဝင်တဲ့ Feature များကို ကြည့်နိုင်ပါတယ်။", reply_markup=plan_keyboard())

@router.callback_query(F.data == "nav:home")
async def home(c: CallbackQuery):
    await c.message.answer("ပင်မ Menu သို့ ပြန်ရောက်ပါပြီ။", reply_markup=menu())
    await c.answer()

@router.callback_query(F.data.startswith("plan:"))
async def plan_action(c: CallbackQuery, session):
    action = c.data.split(":", 1)[1]
    uid = c.from_user.id
    if action == "current":
        ent = await session.get(Entitlement, uid)
        if ent is None:
            text = "လက်ရှိ Plan: FREE"
        else:
            text = f"လက်ရှိ Plan: {ent.plan.upper()}\nသက်တမ်း: {ent.expires_at or 'Lifetime / မကုန်ဆုံး'}"
    elif action == "free":
        text = "🆓 FREE PLAN\n• ဝင်ငွေ/အသုံးစရိတ် မှတ်တမ်း\n• Daily / Monthly Summary\n• Basic Budget\n• Basic reports"
    elif action == "plus":
        text = "⭐ PLUS PLAN\n• Advanced Analytics\n• Multiple Wallets\n• Recurring Transactions\n• Debt / Loan Tracking\n• Savings Goals\n• Advanced Excel Export\n\nဈေးနှုန်းများကို Admin သတ်မှတ်ပြီးပါက ဒီနေရာတွင် ပြသပါမည်။"
    elif action == "lifetime":
        text = "👑 LIFETIME PLAN\n• Plus Plan Feature များ\n• တစ်ကြိမ်ဝယ်ယူပြီး Lifetime Access\n\nဈေးနှုန်းကို Admin သတ်မှတ်ပြီးပါက ပြသပါမည်။"
    else:
        rows = list(await session.scalars(select(PlanPrice).where(PlanPrice.active.is_(True)).order_by(PlanPrice.plan, PlanPrice.term, PlanPrice.currency)))
        prices = [f"• {r.plan.upper()} / {r.term}: {r.amount:,.2f} {r.currency}" for r in rows]
        text = "💳 Purchase Information\n" + ("\n".join(prices) if prices else "လက်ရှိ ဈေးနှုန်း မသတ်မှတ်ရသေးပါ။") + "\n\nPayment checkout ကို မချိတ်ဆက်ရသေးပါ။ ငွေလွှဲပြီးကြောင်း အတည်ပြုချက်ကို အလိုအလျောက် မပြုလုပ်ပါ။ Support မှတစ်ဆင့် ဆက်သွယ်ပါ။"
    await c.message.answer(text, reply_markup=plan_keyboard())
    await c.answer()

@router.message(F.text == "👛 Wallets")
async def wallet_menu(m: Message, session):
    rows = list(await session.scalars(select(Wallet).where(Wallet.user_id == m.from_user.id).order_by(Wallet.id)))
    body = "\n".join(f"#{w.id} {w.name} — {w.opening_balance:,.2f} {w.currency}" for w in rows) or "Wallet မရှိသေးပါ။"
    await m.answer("👛 Wallets\n" + body + "\n\nWallet အသစ်ဖန်တီးခြင်းနှင့် Transfer အတွက် လက်ရှိ version တွင် command flow လိုအပ်နေသေးသည်။", reply_markup=menu())

@router.message(F.text == "💳 Debt / Loan")
async def debt_menu(m: Message, session):
    rows = list(await session.scalars(select(Debt).where(Debt.user_id == m.from_user.id, Debt.status == "open").order_by(Debt.id)))
    body = "\n".join(f"#{d.id} {d.direction} — {d.person}: {d.outstanding:,.2f} {d.currency}" for d in rows) or "ဖွင့်ထားသော Debt မရှိပါ။"
    await m.answer("💳 Debt / Loan\n" + body + "\n\nအသစ်ထည့်ခြင်းနှင့် ပြန်ဆပ်ခြင်း Button Flow ကို ဆက်လက်တည်ဆောက်ရန် လိုအပ်ပါသည်။", reply_markup=menu())

@router.message(F.text == "🔁 Recurring")
async def recurring_menu(m: Message, session):
    rows = list(await session.scalars(select(RecurringSchedule).where(RecurringSchedule.user_id == m.from_user.id, RecurringSchedule.active.is_(True))))
    body = "\n".join(f"#{r.id} {r.kind} {r.amount:,.2f} {r.currency} · {r.frequency}" for r in rows) or "Recurring Schedule မရှိသေးပါ။"
    await m.answer("🔁 Recurring\n" + body + "\n\nSchedule အသစ်ဖန်တီးခြင်းအတွက် Button Flow ကို ဆက်လက်တည်ဆောက်ရန် လိုအပ်ပါသည်။", reply_markup=menu())

@router.message(F.text == "🧾 Receipts")
async def receipts_menu(m: Message):
    await m.answer("🧾 Receipt သိမ်းဆည်းရန် ဒီနေရာသို့ ဓာတ်ပုံပို့ပါ။", reply_markup=menu())

@router.message(F.text == "📊 Reports")
async def reports_menu(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📈 Dashboard", callback_data="report:dashboard"), InlineKeyboardButton(text="📊 Analytics", callback_data="report:analytics")],
        [InlineKeyboardButton(text="📤 Excel Export", callback_data="report:export")],
        [InlineKeyboardButton(text="⬅️ Main Menu", callback_data="nav:home")],
    ])
    await m.answer("📊 Reports Menu", reply_markup=kb)

@router.callback_query(F.data.startswith("report:"))
async def report_action(c: CallbackQuery):
    await c.answer("ဒီ Report ကို လက်ရှိ Menu မှတစ်ဆင့် မချိတ်ဆက်ရသေးပါ။", show_alert=True)

@router.message(F.text == "⚙️ Settings")
async def settings_menu(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📂 Categories", callback_data="settings:categories")],
        [InlineKeyboardButton(text="🔔 Monthly Report", callback_data="settings:monthly")],
        [InlineKeyboardButton(text="🔐 Privacy", callback_data="settings:privacy")],
        [InlineKeyboardButton(text="⬅️ Main Menu", callback_data="nav:home")],
    ])
    await m.answer("⚙️ Settings", reply_markup=kb)

@router.callback_query(F.data.startswith("settings:"))
async def settings_action(c: CallbackQuery):
    await c.answer("ဒီ Setting ကို Button Flow အဖြစ် ဆက်လက်ချိတ်ဆက်ရန် လိုအပ်ပါသည်။", show_alert=True)

@router.message(F.text == "🎯 Budget & Savings")
async def budget_savings_menu(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Budget", callback_data="budget:view"), InlineKeyboardButton(text="🐷 Savings Goals", callback_data="budget:savings")],
        [InlineKeyboardButton(text="⬅️ Main Menu", callback_data="nav:home")],
    ])
    await m.answer("🎯 Budget & Savings", reply_markup=kb)

@router.callback_query(F.data.startswith("budget:"))
async def budget_action(c: CallbackQuery):
    await c.answer("ဒီလုပ်ဆောင်ချက်ကို Button Flow အဖြစ် ဆက်လက်ချိတ်ဆက်ရန် လိုအပ်ပါသည်။", show_alert=True)
