from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import (
    Message, CallbackQuery, KeyboardButton, ReplyKeyboardMarkup,
    InlineKeyboardButton, InlineKeyboardMarkup, BufferedInputFile,
)
from sqlalchemy import select, func
from app.db import Category, Transaction, SavingsGoal, User
from app.extended_db import (
    Wallet, WalletTransfer, Debt, DebtPayment, RecurringSchedule, Receipt,
    UserPreference, Entitlement, PlanPrice, MembershipPlan,
)
from app.services import (
    parse_amount, set_budget, get_user_budgets, budget_progress,
    create_savings_goal, get_user_savings_goals, contribute_savings_goal,
    create_category, remove_category, get_user_transactions, lifetime_summary, register_user,
    category_summary, excel_file,
)
from app.scheduling import next_run_at
from app.states import EditTransaction, AddTransaction
from app.keyboards import category_keyboard
from app.plans import has_feature, effective_plan

router = Router()
router.message.filter(F.chat.type == "private")


FEATURE_LABELS = {
    "wallets": "Wallets", "debt": "Debt / Loan", "recurring": "Recurring",
    "savings": "Savings Goals", "analytics": "Advanced Reports / Excel Export",
    "excel_export": "Excel Export", "receipts": "Receipts",
    "scheduled_reports": "Scheduled Reports",
}


def callback_feature(data):
    if data.startswith(("wallet:", "walletcurrency:", "txwallet:")): return "wallets"
    if data.startswith(("debt:", "debtcurrency:")): return "debt"
    if data.startswith(("recurring:", "reccurrency:", "recfreq:")): return "recurring"
    if data.startswith(("goal:", "goalcurrency:")): return "savings"
    if data.startswith("receipt:"): return "receipts"
    if data.startswith("settings:monthly:"): return "scheduled_reports"
    if data in {"report:analytics", "report:range"}: return "analytics"
    if data == "report:export": return "excel_export"
    return None


class ButtonPlanGuard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        feature = callback_feature(event.data or "") if isinstance(event, CallbackQuery) else None
        if feature and event.from_user.id not in data["settings"].admin_user_ids:
            entitlement = await data["session"].get(Entitlement, event.from_user.id)
            if not has_feature(entitlement, feature):
                await event.answer(f"{FEATURE_LABELS[feature]} ကို Paid Plan ဖြင့် အသုံးပြုနိုင်ပါတယ်။", show_alert=True)
                return None
        if isinstance(event, Message):
            text = (event.text or "").strip()
            feature = {
                "👛 Wallets": "wallets", "💳 Debt / Loan": "debt",
                "🔁 Recurring": "recurring", "🧾 Receipts": "receipts",
            }.get(text)
            state = data.get("state")
            current_state = await state.get_state() if state is not None else None
            state_features = {
                "wallet_name": "wallets", "wallet_currency": "wallets", "wallet_balance": "wallets", "wallet": "wallets",
                "transfer_amount": "wallets", "debt_person": "debt", "debt_currency": "debt",
                "debt_amount": "debt", "debt_pay_amount": "debt",
                "recurring_amount": "recurring", "recurring_currency": "recurring",
                "recurring_category": "recurring", "recurring_frequency": "recurring",
                "goal_title": "savings", "goal_currency": "savings", "goal_target": "savings",
                "goal_contribution": "savings", "export_range": "analytics",
            }
            if current_state:
                state_name = current_state.rsplit(":", 1)[-1]
                feature = feature or state_features.get(state_name)
                flow_data = await state.get_data()
                if flow_data.get("wallet_id") is not None:
                    feature = "wallets"
            if feature and event.from_user.id not in data["settings"].admin_user_ids:
                entitlement = await data["session"].get(Entitlement, event.from_user.id)
                if not has_feature(entitlement, feature):
                    if state is not None:
                        await state.clear()
                    await event.answer(f"{FEATURE_LABELS[feature]} ကို Plus / Lifetime Plan ဖြင့် အသုံးပြုနိုင်ပါတယ်။")
                    return None
        return await handler(event, data)


router.callback_query.middleware(ButtonPlanGuard())
router.message.middleware(ButtonPlanGuard())


class Flow(StatesGroup):
    wallet_name = State()
    wallet_currency = State()
    wallet_balance = State()
    transfer_source = State()
    transfer_target = State()
    transfer_amount = State()
    debt_direction = State()
    debt_person = State()
    debt_currency = State()
    debt_amount = State()
    debt_pay_amount = State()
    recurring_kind = State()
    recurring_amount = State()
    recurring_currency = State()
    recurring_category = State()
    recurring_frequency = State()
    budget_currency = State()
    budget_period = State()
    budget_amount = State()
    goal_title = State()
    goal_currency = State()
    goal_target = State()
    goal_contribution = State()
    category_kind = State()
    category_name = State()
    search_term = State()
    price_plan = State()
    price_term = State()
    price_currency = State()
    price_amount = State()
    grant_user = State()
    grant_plan = State()
    grant_days = State()
    export_range = State()


def uid(event):
    return event.from_user.id


def menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="➕ အသုံးစရိတ်"), KeyboardButton(text="💰 ဝင်ငွေ")],
        [KeyboardButton(text="📅 ဒီနေ့စာရင်း"), KeyboardButton(text="🗓 လစဉ်စာရင်း")],
        [KeyboardButton(text="📋 မှတ်တမ်း"), KeyboardButton(text="📈 Dashboard")],
        [KeyboardButton(text="🔎 Search"), KeyboardButton(text="📊 Reports")],
        [KeyboardButton(text="👛 Wallets"), KeyboardButton(text="💳 Debt / Loan")],
        [KeyboardButton(text="🔁 Recurring"), KeyboardButton(text="🧾 Receipts")],
        [KeyboardButton(text="🎯 Budget & Savings"), KeyboardButton(text="🗂 Categories")],
        [KeyboardButton(text="💎 Plans & Membership"), KeyboardButton(text="⚙️ Settings")],
    ], resize_keyboard=True, input_field_placeholder="Menu မှ ရွေးချယ်ပါ…")


def inline(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
        for row in rows
    ])


def home_kb():
    return inline([[("⬅️ Main Menu", "nav:home")]])

def plan_keyboard():
    return inline([
        [("🆓 Free", "plan:free"), ("⭐ Plus", "plan:plus")],
        [("💎 Pro", "plan:pro"), ("👨‍👩‍👧‍👦 Family", "plan:family")],
        [("📋 လက်ရှိ Plan", "plan:current")],
        [("⬅️ Main Menu", "nav:home")],
    ])@router.message(F.text == "💎 Plans & Membership")
async def plans_menu(m: Message, session, settings):
    ent = await session.get(Entitlement, uid(m))
    plans = list(await session.scalars(
        select(MembershipPlan).where(MembershipPlan.active.is_(True)).order_by(MembershipPlan.sort_order)
    ))
    prices = list(await session.scalars(
        select(PlanPrice).where(PlanPrice.active.is_(True)).order_by(PlanPrice.plan, PlanPrice.term, PlanPrice.currency)
    ))
    lines = ["💎 Membership Center", f"လက်ရှိ Plan: {effective_plan(ent).upper()}", ""]
    for plan in plans:
        lines.append(f"• {plan.name} — {plan.description or 'အသေးစိတ်မရှိသေးပါ'}")
        plan_prices = [p for p in prices if p.plan == plan.code]
        lines.extend(f"  {p.term}: {p.amount:,.2f} {p.currency}" for p in plan_prices)
    lines += ["", "Plan ဈေးနှုန်းများကို Admin က သတ်မှတ်ပေးသည့်အခါ ပြသပါမည်။"]
    buttons = [[(f"{p.name}", f"plan:{p.code}")] for p in plans]
    buttons += [[("📋 လက်ရှိ Plan", "plan:current")]]
    if uid(m) in settings.admin_user_ids:
        buttons += [[("🛠 Admin Panel", "admin:home")]]
    buttons += [[("⬅️ Main Menu", "nav:home")]]
    await m.answer("\\n".join(lines), reply_markup=inline(buttons))
@router.callback_query(F.data.startswith("plan:"))
async def plan_action(c: CallbackQuery, session, settings):
    parts = c.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    ent = await session.get(Entitlement, uid(c))
    if action == "current":
        body = f"လက်ရှိ Plan: {effective_plan(ent).upper()}\\nသက်တမ်း: {ent.expires_at or 'မကုန်ဆုံး'}" if ent else "လက်ရှိ Plan: FREE"
    else:
        plan = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == action, MembershipPlan.active.is_(True)))
        if plan is None:
            await c.answer("Plan မတွေ့ပါ သို့မဟုတ် ပိတ်ထားပါတယ်။", show_alert=True)
            return
        prices = list(await session.scalars(select(PlanPrice).where(PlanPrice.plan == plan.code, PlanPrice.active.is_(True)).order_by(PlanPrice.term, PlanPrice.currency)))
        body = f"{plan.name.upper()}\\n{plan.description or ''}"
        if prices:
            body += "\\n\\nဈေးနှုန်း:\\n" + "\\n".join(f"{p.term}: {p.amount:,.2f} {p.currency}" for p in prices)
        else:
            body += "\\n\\nဈေးနှုန်း မသတ်မှတ်ရသေးပါ။"
        body += "\\n\\nဝယ်ယူမှုစနစ်ကို မဖွင့်ရသေးပါ။"
    await c.message.answer(body, reply_markup=plan_keyboard())
    await c.answer()
@router.callback_query(F.data == "admin:home")
async def admin_home(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    total_users = await session.scalar(select(func.count()).select_from(User)) or 0
    active_members = await session.scalar(select(func.count()).select_from(Entitlement).where(Entitlement.plan.in_(("plus", "pro", "family")))) or 0
    plan_count = await session.scalar(select(func.count()).select_from(MembershipPlan).where(MembershipPlan.active.is_(True))) or 0
    price_count = await session.scalar(select(func.count()).select_from(PlanPrice).where(PlanPrice.active.is_(True))) or 0
    await c.message.answer(
        f"🛠 Admin Dashboard\\nTotal Users: {total_users}\\nPaid Memberships: {active_members}\\nActive Plans: {plan_count}\\nActive Prices: {price_count}",
        reply_markup=inline([
            [("💲 Set Plan Price", "admin:price"), ("🎟 Grant Plan", "admin:grant")],
            [("📦 Plan Catalog", "admin:plans")],
            [("⬅️ Main Menu", "nav:home")],
        ])
    )
    await c.answer()


@router.callback_query(F.data == "admin:plans")
async def admin_plans(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    rows = list(await session.scalars(select(MembershipPlan).order_by(MembershipPlan.sort_order)))
    lines = ["📦 Membership Plan Catalog"]
    buttons = []
    for row in rows:
        lines.append(f"• {row.name} ({row.code}) — {'Active' if row.active else 'Inactive'}")
        buttons.append([(f"{'ပိတ်ရန်' if row.active else 'ဖွင့်ရန်'}: {row.name}", f"admin:plantoggle:{row.code}")])
    await c.message.answer("\\n".join(lines), reply_markup=inline(buttons + [[("⬅️ Admin Dashboard", "admin:home")]]))
    await c.answer()


@router.callback_query(F.data.startswith("admin:plantoggle:"))
async def admin_plan_toggle(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    code = c.data.rsplit(":", 1)[1]
    row = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == code))
    if row is None:
        await c.answer("Plan မတွေ့ပါ။", show_alert=True); return
    if row.code == "free":
        await c.answer("Free Plan ကို ပိတ်၍မရပါ။", show_alert=True); return
    row.active = not row.active
    await session.commit()
    await c.answer("Plan အခြေအနေ ပြောင်းပြီးပါပြီ။")
    await admin_plans(c, settings, session)

