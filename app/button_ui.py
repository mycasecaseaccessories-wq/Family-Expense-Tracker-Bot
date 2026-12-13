from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import (
    Message, CallbackQuery, PreCheckoutQuery, LabeledPrice, KeyboardButton, ReplyKeyboardMarkup,
    InlineKeyboardButton, InlineKeyboardMarkup, BufferedInputFile,
)
from sqlalchemy import select, func
from app.db import Category, Transaction, SavingsGoal, User
from app.extended_db import (
    Wallet, WalletTransfer, Debt, DebtPayment, RecurringSchedule, Receipt,
    UserPreference, Entitlement, PlanPrice, MembershipPlan, MembershipOrder,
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
                    await event.answer(f"{FEATURE_LABELS[feature]} ကို Paid Plan ဖြင့် အသုံးပြုနိုင်ပါတယ်။")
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
    admin_plan_code = State()
    admin_plan_name = State()
    admin_plan_description = State()
    admin_user_search = State()
    admin_extend_days = State()


def uid(event):
    return event.from_user.id


def menu(is_admin=False):
    rows = [
        [KeyboardButton(text="➕ အသုံးစရိတ်"), KeyboardButton(text="💰 ဝင်ငွေ")],
        [KeyboardButton(text="📅 ဒီနေ့စာရင်း"), KeyboardButton(text="🗓 လစဉ်စာရင်း")],
        [KeyboardButton(text="📋 မှတ်တမ်း"), KeyboardButton(text="📈 Dashboard")],
        [KeyboardButton(text="🔎 Search"), KeyboardButton(text="📊 Reports")],
        [KeyboardButton(text="👛 Wallets"), KeyboardButton(text="💳 Debt / Loan")],
        [KeyboardButton(text="🔁 Recurring"), KeyboardButton(text="🧾 Receipts")],
        [KeyboardButton(text="🎯 Budget & Savings"), KeyboardButton(text="🗂 Categories")],
        [KeyboardButton(text="💎 Plans & Membership"), KeyboardButton(text="👨‍👩‍👧‍👦 Family Space")],
        [KeyboardButton(text="⚙️ Settings")],
    ]
    if is_admin:
        rows.append([KeyboardButton(text="🛠 Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Menu မှ ရွေးချယ်ပါ…")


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
    ])

def pick_currency(prefix):
    return inline([[("MMK", f"{prefix}:MMK"), ("THB", f"{prefix}:THB"), ("⭐ Stars", f"{prefix}:XTR")],
                   [("❌ Cancel", "flow:cancel")]])


async def ask(m, state, prompt, next_state, reply_markup=None):
    await state.set_state(next_state)
    await m.answer(prompt, reply_markup=reply_markup)


async def owned_wallet(session, user_id, wallet_id):
    return await session.scalar(select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id))


@router.message(F.text == "💎 Plans & Membership")
async def plans_menu(m: Message, session, settings):
    ent = await session.get(Entitlement, uid(m))
    plans = list(await session.scalars(select(MembershipPlan).where(MembershipPlan.active.is_(True)).order_by(MembershipPlan.sort_order)))
    prices = list(await session.scalars(select(PlanPrice).where(PlanPrice.active.is_(True), PlanPrice.currency == "XTR").order_by(PlanPrice.plan, PlanPrice.term)))
    lines = ["💎 Membership Center", f"လက်ရှိ Plan: {effective_plan(ent).upper()}", ""]
    for plan in plans:
        lines.append(f"• {plan.name} — {plan.description or 'အသေးစိတ်မရှိသေးပါ'}")
        lines.extend(f"  {p.term}: {p.amount:,.2f} {p.currency}" for p in prices if p.plan == plan.code)
    lines += ["", "ဈေးနှုန်းမသတ်မှတ်ရသေးသော Plan များကို Admin က ပြင်ဆင်ပေးပါမည်။"]
    buttons = [[(p.name, f"plan:{p.code}")] for p in plans]
    buttons += [[("📋 လက်ရှိ Plan", "plan:current")]]
    if uid(m) in settings.admin_user_ids:
        buttons += [[("🛠 Admin Panel", "admin:home")]]
    buttons += [[("⬅️ Main Menu", "nav:home")]]
    await m.answer("\n".join(lines), reply_markup=inline(buttons))

@router.callback_query(F.data == "nav:home")
async def nav_home(c: CallbackQuery, state: FSMContext, settings):
    await state.clear()
    await c.message.answer("ပင်မ Menu", reply_markup=menu(uid(c) in settings.admin_user_ids))
    await c.answer()


@router.callback_query(F.data == "flow:cancel")
async def flow_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("လုပ်ဆောင်မှုကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=menu())
    await c.answer()


@router.callback_query(F.data.startswith("plan:"))
async def plan_action(c: CallbackQuery, session, settings):
    action = c.data.split(":", 1)[1]
    ent = await session.get(Entitlement, uid(c))
    if action == "back":
        await c.message.answer("💎 Membership Plans", reply_markup=plan_keyboard())
        await c.answer()
        return
    if action == "current":
        body = f"လက်ရှိ Plan: {effective_plan(ent).upper()}\\nသက်တမ်း: {ent.expires_at or 'မကုန်ဆုံး'}" if ent else "လက်ရှိ Plan: FREE"
        await c.message.answer(body, reply_markup=plan_keyboard())
        await c.answer()
        return
    plan = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == action, MembershipPlan.active.is_(True)))
    if plan is None:
        await c.answer("Plan မတွေ့ပါ သို့မဟုတ် ပိတ်ထားပါတယ်။", show_alert=True); return
    prices = list(await session.scalars(select(PlanPrice).where(PlanPrice.plan == plan.code, PlanPrice.active.is_(True), PlanPrice.currency == "XTR").order_by(PlanPrice.term)))
    stars = [p for p in prices if p.currency == "XTR" and p.term in {"1", "3", "6", "12"}]
    body = f"{plan.name.upper()}\\n{plan.description or ''}"
    if prices:
        body += "\\n\\nဈေးနှုန်း:\\n" + "\\n".join(f"{p.term} လ: {p.amount:,.0f} {p.currency}" for p in prices)
    else:
        body += "\\n\\nဈေးနှုန်း မသတ်မှတ်ရသေးပါ။"
    buttons = [[(f"{p.term} လ — ⭐ {int(p.amount)} Stars", f"planbuy:{plan.code}:{p.term}")] for p in stars]
    if not stars:
        body += "\\n\\nTelegram Stars ဈေးနှုန်းကို Admin က သတ်မှတ်ပြီးမှ ဝယ်ယူနိုင်ပါမည်။"
    buttons += [[("⬅️ Plans", "plan:back")]]
    await c.message.answer(body, reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data == "plan:back")
async def plan_back(c: CallbackQuery):
    await c.message.answer("💎 Membership Plans", reply_markup=plan_keyboard())
    await c.answer()


def add_months(value, months):
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    import calendar
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


@router.callback_query(F.data.startswith("planbuy:"))
async def plan_buy_stars(c: CallbackQuery, session, settings):
    parts = c.data.split(":")
    if len(parts) != 3:
        await c.answer("ဝယ်ယူမှုအချက်အလက် မမှန်ပါ။", show_alert=True); return
    _, code, term = parts
    if term not in {"1", "3", "6", "12"}:
        await c.answer("သက်တမ်း မမှန်ပါ။", show_alert=True); return
    plan = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == code, MembershipPlan.active.is_(True)))
    price = await session.scalar(select(PlanPrice).where(PlanPrice.plan == code, PlanPrice.term == term, PlanPrice.currency == "XTR", PlanPrice.active.is_(True)))
    if plan is None or price is None:
        await c.answer("Plan သို့မဟုတ် Stars ဈေးနှုန်း မရရှိသေးပါ။", show_alert=True); return
    amount = int(price.amount)
    if amount <= 0 or Decimal(amount) != Decimal(price.amount):
        await c.answer("Stars ဈေးနှုန်းသည် အပေါင်းကိန်းပြည့် ဖြစ်ရပါမည်။", show_alert=True); return
    payload = f"fetb:{uid(c)}:{code}:{term}:{uuid4().hex[:12]}"
    order = MembershipOrder(user_id=uid(c), plan_code=code, term=term, currency="XTR", amount=amount, payload=payload, status="pending")
    session.add(order)
    await session.commit()
    await c.bot.send_invoice(
        chat_id=uid(c),
        title=f"{plan.name} Membership",
        description=f"{term} month(s) Family Expense Tracker subscription",
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{plan.name} — {term} month(s)", amount=amount)],
    )
    await c.answer("Invoice ပို့ပြီးပါပြီ။")


@router.pre_checkout_query()
async def membership_pre_checkout(query: PreCheckoutQuery, session):
    order = await session.scalar(select(MembershipOrder).where(MembershipOrder.payload == query.invoice_payload, MembershipOrder.user_id == query.from_user.id))
    if order is None or order.status != "pending" or query.currency != "XTR" or query.total_amount != order.amount:
        await query.answer(ok=False, error_message="ဤဝယ်ယူမှု မမှန်ကန်ပါ။ Plan ကို ပြန်ရွေးချယ်ပါ။")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def membership_successful_payment(message: Message, session, settings):
    payment = message.successful_payment
    order = await session.scalar(select(MembershipOrder).where(MembershipOrder.payload == payment.invoice_payload, MembershipOrder.user_id == uid(message)))
    if order is None:
        await message.answer("Payment ရရှိကြောင်း တွေ့ရှိသော်လည်း Order မတွေ့ပါ။ Admin ကို ဆက်သွယ်ပါ။")
        return
    if order.status == "paid":
        await message.answer("ဤ Payment ကို အရင်က အတည်ပြုပြီးပါပြီ။")
        return
    if order.status != "pending":
        await message.answer("ဤ Order သည် Pending မဟုတ်တော့ပါ။ Admin စစ်ဆေးရန် လိုအပ်ပါသည်။")
        return
    if payment.currency != "XTR" or payment.total_amount != order.amount:
        await message.answer("Payment အချက်အလက် မကိုက်ညီပါ။ Admin ကို ဆက်သွယ်ပါ။")
        return
    plan = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == order.plan_code, MembershipPlan.active.is_(True)))
    if plan is None:
        order.status = "review"
        await session.commit()
        await message.answer("Plan ကို ယာယီပိတ်ထားသောကြောင့် Admin စစ်ဆေးရန် လိုအပ်ပါသည်။")
        return
    now = datetime.now(timezone.utc)
    ent = await session.get(Entitlement, uid(message))
    start = now
    if ent and ent.expires_at:
        expiry = ent.expires_at if ent.expires_at.tzinfo else ent.expires_at.replace(tzinfo=timezone.utc)
        if expiry > now:
            start = expiry
    if ent is None:
        ent = Entitlement(user_id=uid(message))
        session.add(ent)
    ent.plan = order.plan_code
    ent.expires_at = add_months(start, int(order.term))
    order.status = "paid"
    order.telegram_payment_charge_id = payment.telegram_payment_charge_id
    order.paid_at = now
    await session.commit()
    for admin_id in settings.admin_user_ids:
        try:
            await message.bot.send_message(admin_id, f"⭐ Stars Payment ရရှိပါပြီ\\nUser: {uid(message)}\\nPlan: {plan.name}\\nTerm: {order.term} months\\nAmount: {order.amount} XTR\\nOrder: #{order.id}")
        except Exception:
            pass
    await message.answer(f"✅ Payment အောင်မြင်ပါပြီ။\\nPlan: {plan.name}\\nသက်တမ်း: {order.term} လ\\nကုန်ဆုံးမည့်ရက်: {ent.expires_at:%Y-%m-%d}", reply_markup=menu())

@router.callback_query(F.data.startswith("txwallet:"))
async def transaction_wallet_select(c: CallbackQuery, state: FSMContext, session):
    if await state.get_state() != AddTransaction.wallet.state:
        await c.answer("ဒီ Wallet ရွေးချယ်မှု သက်တမ်းကုန်သွားပါပြီ။", show_alert=True)
        return
    data = await state.get_data()
    choice = c.data.split(":", 1)[1]
    if choice == "none":
        wallet_id = None
    elif choice.isdigit():
        wallet = await owned_wallet(session, uid(c), int(choice))
        if wallet is None or wallet.currency != data.get("currency"):
            await c.answer("သင့် Wallet မဟုတ်ပါ သို့မဟုတ် Currency မတူပါ။", show_alert=True)
            return
        wallet_id = wallet.id
    else:
        await c.answer("ရွေးချယ်မှု မမှန်ကန်ပါ။", show_alert=True)
        return
    await state.update_data(wallet_id=wallet_id)
    await state.set_state(AddTransaction.category)
    kind = (await state.get_data()).get("kind", "expense")
    rows = await session.scalars(
        select(Category.name).where(Category.user_id == uid(c), Category.kind == kind).order_by(Category.id)
    )
    await c.message.answer(
        "Category ကို Button နဲ့ရွေးပါ။ မရှိသေးရင် ကိုယ်ပိုင်အမည်ကို ရိုက်ထည့်နိုင်ပါတယ်။",
        reply_markup=category_keyboard(list(rows)),
    )
    await c.answer()


@router.message(F.text == "👛 Wallets")
async def wallet_menu(m: Message, session):
    rows = await get_wallet_balances(session, uid(m))
    body = "\n".join(
        f"#{w.id} {w.name} · လက်ကျန် {balance:,.2f} {w.currency}"
        for w, balance in rows
    ) or "Wallet မရှိသေးပါ။"
    buttons = [[(f"🔁 Transfer #{w.id}", f"wallet:from:{w.id}")] for w, _ in rows]
    buttons += [[("➕ Wallet အသစ်", "wallet:add")], [("⬅️ Main Menu", "nav:home")]]
    await m.answer("👛 Wallets · Opening Balance + Wallet ချိတ်ထားသော Income/Expense + Transfers\nယခင် Wallet မချိတ်ထားသော Transaction များကို Wallet Balance ထဲ မထည့်တွက်ပါ။\n" + body, reply_markup=inline(buttons))


@router.callback_query(F.data == "wallet:add")
async def wallet_add(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await ask(c.message, state, "Wallet အမည်ထည့်ပါ။", Flow.wallet_name)
    await c.answer()


@router.message(Flow.wallet_name)
async def wallet_name(m: Message, state: FSMContext):
    name = (m.text or "").strip()[:64]
    if not name:
        await m.answer("အမည်ထည့်ပါ။"); return
    await state.update_data(name=name)
    await ask(m, state, "Currency ရွေးပါ။", Flow.wallet_currency, pick_currency("walletcurrency"))


@router.callback_query(F.data.startswith("walletcurrency:"))
async def wallet_currency(c: CallbackQuery, state: FSMContext):
    currency = c.data.split(":")[1]
    await state.update_data(currency=currency)
    await ask(c.message, state, "Opening Balance ထည့်ပါ။ သုညလည်း ရပါတယ်။", Flow.wallet_balance)
    await c.answer()


@router.message(Flow.wallet_balance)
async def wallet_balance(m: Message, state: FSMContext, session):
    try:
        raw = (m.text or "").strip()
        amount = Decimal("0") if raw == "0" else parse_amount(raw)
    except ValueError as e:
        await m.answer(str(e)); return
    data = await state.get_data()
    duplicate = await session.scalar(select(Wallet).where(Wallet.user_id == uid(m), Wallet.name == data["name"]))
    if duplicate:
        await m.answer("ဒီအမည်နဲ့ Wallet ရှိပြီးသားပါ။"); return
    row = Wallet(user_id=uid(m), name=data["name"], currency=data["currency"], opening_balance=amount)
    session.add(row); await session.commit(); await state.clear()
    await m.answer(f"✅ Wallet ဖန်တီးပြီးပါပြီ။ #{row.id} {row.name}", reply_markup=menu())


@router.callback_query(F.data.startswith("wallet:from:"))
async def transfer_from(c: CallbackQuery, state: FSMContext, session):
    try: wid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    source = await owned_wallet(session, uid(c), wid)
    if not source: await c.answer("သင့် Wallet မဟုတ်ပါ။", show_alert=True); return
    targets = list(await session.scalars(select(Wallet).where(Wallet.user_id == uid(c), Wallet.id != wid, Wallet.currency == source.currency)))
    if not targets: await c.answer("Currency တူသော အခြား Wallet မရှိသေးပါ။", show_alert=True); return
    await state.clear(); await state.update_data(source_id=wid)
    await c.message.answer("လက်ခံမည့် Wallet ရွေးပါ။", reply_markup=inline([[ (f"{w.name} (#{w.id})", f"wallet:to:{w.id}") ] for w in targets] + [[("Cancel", "flow:cancel")]]))
    await c.answer()


@router.callback_query(F.data.startswith("wallet:to:"))
async def transfer_to(c: CallbackQuery, state: FSMContext, session):
    data = await state.get_data()
    try: target_id = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    source = await owned_wallet(session, uid(c), data.get("source_id"))
    target = await owned_wallet(session, uid(c), target_id)
    if not source or not target or source.id == target.id or source.currency != target.currency:
        await c.answer("Wallet မမှန်ကန်ပါ။", show_alert=True); return
    await state.update_data(target_id=target_id)
    await ask(c.message, state, f"{source.name} → {target.name}\nTransfer Amount ထည့်ပါ။", Flow.transfer_amount)
    await c.answer()


@router.message(Flow.transfer_amount)
async def transfer_amount(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    source = await owned_wallet(session, uid(m), data["source_id"])
    target = await owned_wallet(session, uid(m), data["target_id"])
    if not source or not target or source.currency != target.currency:
        await state.clear(); await m.answer("Wallet မတွေ့ပါ။ ပြန်စတင်ပါ။", reply_markup=menu()); return
    source_balance = await get_wallet_balance(session, uid(m), source.id)
    if source_balance is None or amount > source_balance:
        await m.answer(f"လက်ကျန်ငွေ မလုံလောက်ပါ။ လက်ရှိလက်ကျန် {source_balance or Decimal('0'):,.2f} {source.currency}")
        return
    session.add(WalletTransfer(user_id=uid(m), from_wallet_id=source.id, to_wallet_id=target.id, amount=amount, currency=source.currency, note=""))
    await session.commit(); await state.clear()
    await m.answer(f"✅ Transfer Ledger မှတ်တမ်းတင်ပြီးပါပြီ။ {amount:,.2f} {source.currency}\nမှတ်ချက်: Wallet balance ကို လက်ရှိတွင် အလိုအလျောက် reconcile မလုပ်သေးပါ။", reply_markup=menu())


@router.message(F.text == "💳 Debt / Loan")
async def debt_menu(m: Message, session):
    rows = list(await session.scalars(select(Debt).where(Debt.user_id == uid(m), Debt.status == "open").order_by(Debt.id)))
    body = "\n".join(f"#{d.id} {d.direction} · {d.person}: {d.outstanding:,.2f} {d.currency}" for d in rows) or "Open Debt မရှိပါ။"
    buttons = [[(f"💸 ပြန်ဆပ် #{d.id}", f"debt:pay:{d.id}")] for d in rows]
    buttons += [[("➕ Debt / Loan အသစ်", "debt:add")], [("⬅️ Main Menu", "nav:home")]]
    await m.answer("💳 Debt / Loan\n" + body, reply_markup=inline(buttons))


@router.callback_query(F.data == "debt:add")
async def debt_add(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("အမျိုးအစားရွေးပါ။", reply_markup=inline([[("ချေးယူထား (Borrowed)", "debt:dir:borrowed"), ("ချေးပေးထား (Lent)", "debt:dir:lent")], [("Cancel", "flow:cancel")]]))
    await c.answer()


@router.callback_query(F.data.startswith("debt:dir:"))
async def debt_direction(c: CallbackQuery, state: FSMContext):
    direction = c.data.rsplit(":", 1)[1]
    if direction not in ("borrowed", "lent"): await c.answer("Invalid", show_alert=True); return
    await state.update_data(direction=direction)
    await ask(c.message, state, "လူအမည်ထည့်ပါ။", Flow.debt_person)
    await c.answer()


@router.message(Flow.debt_person)
async def debt_person(m: Message, state: FSMContext):
    person = (m.text or "").strip()[:100]
    if not person: await m.answer("အမည်ထည့်ပါ။"); return
    await state.update_data(person=person)
    await ask(m, state, "Currency ရွေးပါ။", Flow.debt_currency, pick_currency("debtcurrency"))


@router.callback_query(F.data.startswith("debtcurrency:"))
async def debt_currency(c: CallbackQuery, state: FSMContext):
    await state.update_data(currency=c.data.split(":")[1])
    await ask(c.message, state, "မူရင်းငွေပမာဏထည့်ပါ။", Flow.debt_amount)
    await c.answer()


@router.message(Flow.debt_amount)
async def debt_amount(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    row = Debt(user_id=uid(m), direction=data["direction"], person=data["person"], currency=data["currency"], principal=amount, outstanding=amount, note="", status="open")
    session.add(row); await session.commit(); await state.clear()
    await m.answer(f"✅ Debt #{row.id} မှတ်တမ်းတင်ပြီးပါပြီ။", reply_markup=menu())


@router.callback_query(F.data.startswith("debt:pay:"))
async def debt_pay_start(c: CallbackQuery, state: FSMContext, session):
    try: did = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Debt).where(Debt.id == did, Debt.user_id == uid(c), Debt.status == "open"))
    if not row: await c.answer("Debt မတွေ့ပါ။", show_alert=True); return
    await state.clear(); await state.update_data(debt_id=did)
    await ask(c.message, state, f"ကျန်ငွေ {row.outstanding:,.2f} {row.currency}\nပေးချေမည့်ပမာဏထည့်ပါ။", Flow.debt_pay_amount)
    await c.answer()


@router.message(Flow.debt_pay_amount)
async def debt_pay_amount(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    row = await session.scalar(select(Debt).where(Debt.id == data["debt_id"], Debt.user_id == uid(m), Debt.status == "open"))
    if not row or amount > row.outstanding:
        await m.answer("Debt မတွေ့ပါ သို့မဟုတ် ပမာဏက ကျန်ငွေထက်များနေပါတယ်။"); return
    row.outstanding -= amount
    if row.outstanding == 0: row.status = "settled"
    session.add(DebtPayment(user_id=uid(m), debt_id=row.id, amount=amount))
    await session.commit(); await state.clear()
    await m.answer(f"✅ ပေးချေပြီးပါပြီ။ ကျန်ငွေ {row.outstanding:,.2f} {row.currency}", reply_markup=menu())


@router.message(F.text == "🔁 Recurring")
async def recurring_menu(m: Message, session):
    rows = list(await session.scalars(select(RecurringSchedule).where(RecurringSchedule.user_id == uid(m)).order_by(RecurringSchedule.id.desc())))
    buttons = [[(f"{'⏸' if r.active else '▶️'} #{r.id} {r.category}", f"recurring:toggle:{r.id}")] for r in rows]
    buttons += [[("➕ Schedule အသစ်", "recurring:add")], [("⬅️ Main Menu", "nav:home")]]
    body = "\n".join(f"#{r.id} {'Active' if r.active else 'Paused'} · {r.kind} {r.amount:,.2f} {r.currency} · {r.frequency}" for r in rows) or "Schedule မရှိသေးပါ။"
    await m.answer("🔁 Recurring\n" + body, reply_markup=inline(buttons))


@router.callback_query(F.data == "recurring:add")
async def recurring_add(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("Expense သို့မဟုတ် Income ရွေးပါ။", reply_markup=inline([[("Expense", "recurring:kind:expense"), ("Income", "recurring:kind:income")], [("Cancel", "flow:cancel")]]))
    await c.answer()


@router.callback_query(F.data.startswith("recurring:kind:"))
async def recurring_kind(c: CallbackQuery, state: FSMContext):
    kind = c.data.rsplit(":", 1)[1]
    if kind not in ("expense", "income"): await c.answer("Invalid", show_alert=True); return
    await state.update_data(kind=kind)
    await ask(c.message, state, "Recurring Amount ထည့်ပါ။", Flow.recurring_amount)
    await c.answer()


@router.message(Flow.recurring_amount)
async def recurring_amount(m: Message, state: FSMContext):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    await state.update_data(amount=str(amount))
    await ask(m, state, "Currency ရွေးပါ။", Flow.recurring_currency, pick_currency("reccurrency"))


@router.callback_query(F.data.startswith("reccurrency:"))
async def recurring_currency(c: CallbackQuery, state: FSMContext):
    await state.update_data(currency=c.data.split(":")[1])
    await ask(c.message, state, "Category အမည်ထည့်ပါ။", Flow.recurring_category)
    await c.answer()


@router.message(Flow.recurring_category)
async def recurring_category(m: Message, state: FSMContext):
    category = (m.text or "").strip()[:64]
    if not category: await m.answer("Category ထည့်ပါ။"); return
    await state.update_data(category=category)
    await c_freq(m, state)


async def c_freq(m, state):
    await state.set_state(Flow.recurring_frequency)
    await m.answer("Frequency ရွေးပါ။", reply_markup=inline([[("နေ့စဉ်", "recfreq:daily"), ("အပတ်စဉ်", "recfreq:weekly"), ("လစဉ်", "recfreq:monthly")], [("Cancel", "flow:cancel")]]))


@router.callback_query(F.data.startswith("recfreq:"))
async def recurring_frequency(c: CallbackQuery, state: FSMContext, session):
    freq = c.data.split(":")[1]
    if freq not in ("daily", "weekly", "monthly"): await c.answer("Invalid", show_alert=True); return
    data = await state.get_data()
    row = RecurringSchedule(user_id=uid(c), kind=data["kind"], amount=Decimal(data["amount"]), currency=data["currency"], category=data["category"], note="", frequency=freq, next_run_at=next_run_at(freq, datetime.now(timezone.utc)), active=True)
    session.add(row); await session.commit(); await state.clear()
    await c.message.answer(f"✅ Recurring #{row.id} ဖန်တီးပြီးပါပြီ။", reply_markup=menu())
    await c.answer()


@router.callback_query(F.data.startswith("recurring:toggle:"))
async def recurring_toggle(c: CallbackQuery, session):
    try: rid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(RecurringSchedule).where(RecurringSchedule.id == rid, RecurringSchedule.user_id == uid(c)))
    if not row: await c.answer("Schedule မတွေ့ပါ။", show_alert=True); return
    row.active = not row.active
    await session.commit()
    await c.answer("Updated")
    await c.message.answer(f"Recurring #{rid}: {'Active' if row.active else 'Paused'}")


@router.message(F.text == "🎯 Budget & Savings")
async def budget_savings(m: Message):
    await m.answer("🎯 Budget & Savings", reply_markup=inline([
        [("🎯 Budget စာရင်း / သတ်မှတ်", "budget:view"), ("➕ Budget သတ်မှတ်", "budget:add")],
        [("🐷 Savings Goals", "goal:view"), ("➕ Goal အသစ်", "goal:add")],
        [("⬅️ Main Menu", "nav:home")],
    ]))


@router.callback_query(F.data == "budget:view")
async def budget_view(c: CallbackQuery, session):
    rows = await get_user_budgets(session, uid(c))
    if not rows: body = "Budget မသတ်မှတ်ရသေးပါ။"
    else: body = "\n".join(f"{b.period} · {b.limit_amount:,.2f} {b.currency}" for b in rows)
    await c.message.answer(body, reply_markup=inline([[("➕ Budget သတ်မှတ်", "budget:add")], [("Main Menu", "nav:home")]]))
    await c.answer()


@router.callback_query(F.data == "budget:add")
async def budget_add(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await ask(c.message, state, "Budget Currency ရွေးပါ။", Flow.budget_currency, pick_currency("budcurrency"))
    await c.answer()


@router.callback_query(F.data.startswith("budcurrency:"))
async def budget_currency(c: CallbackQuery, state: FSMContext):
    await state.update_data(currency=c.data.split(":")[1])
    await c.message.answer("Period ရွေးပါ။", reply_markup=inline([[("Daily", "budperiod:daily"), ("Monthly", "budperiod:monthly")], [("Cancel", "flow:cancel")]]))
    await state.set_state(Flow.budget_period); await c.answer()


@router.callback_query(F.data.startswith("budperiod:"))
async def budget_period(c: CallbackQuery, state: FSMContext):
    await state.update_data(period=c.data.split(":")[1])
    await ask(c.message, state, "Budget Amount ထည့်ပါ။", Flow.budget_amount)
    await c.answer()


@router.message(Flow.budget_amount)
async def budget_amount(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    row = await set_budget(session, uid(m), data["currency"], data["period"], amount)
    await state.clear()
    await m.answer(f"✅ {row.period} Budget {row.limit_amount:,.2f} {row.currency} သတ်မှတ်ပြီးပါပြီ။", reply_markup=menu())


@router.callback_query(F.data == "goal:view")
async def goal_view(c: CallbackQuery, session):
    rows = await get_user_savings_goals(session, uid(c))
    if not rows:
        await c.message.answer("Savings Goal မရှိသေးပါ။", reply_markup=inline([[("➕ Goal အသစ်", "goal:add")], [("Main Menu", "nav:home")]]))
    else:
        buttons = [[(f"➕ ငွေဖြည့် #{g.id}", f"goal:contribute:{g.id}")] for g in rows]
        buttons += [[("➕ Goal အသစ်", "goal:add")], [("Main Menu", "nav:home")]]
        body = "\n\n".join(f"#{g.id} {g.title}\n{g.saved_amount:,.2f}/{g.target_amount:,.2f} {g.currency} ({g.saved_amount/g.target_amount*100:.1f}%)" for g in rows)
        await c.message.answer(body, reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data == "goal:add")
async def goal_add(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await ask(c.message, state, "Savings Goal အမည်ထည့်ပါ။", Flow.goal_title)
    await c.answer()


@router.message(Flow.goal_title)
async def goal_title(m: Message, state: FSMContext):
    title = (m.text or "").strip()[:100]
    if not title: await m.answer("အမည်ထည့်ပါ။"); return
    await state.update_data(title=title)
    await ask(m, state, "Currency ရွေးပါ။", Flow.goal_currency, pick_currency("goalcurrency"))


@router.callback_query(F.data.startswith("goalcurrency:"))
async def goal_currency(c: CallbackQuery, state: FSMContext):
    await state.update_data(currency=c.data.split(":")[1])
    await ask(c.message, state, "Target Amount ထည့်ပါ။", Flow.goal_target)
    await c.answer()


@router.message(Flow.goal_target)
async def goal_target(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    goal = await create_savings_goal(session, uid(m), data["title"], data["currency"], amount)
    await state.clear()
    await m.answer(f"✅ Goal #{goal.id} ဖန်တီးပြီးပါပြီ။", reply_markup=menu())


@router.callback_query(F.data.startswith("goal:contribute:"))
async def goal_contribute_start(c: CallbackQuery, state: FSMContext, session):
    try: gid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    goal = await session.scalar(select(SavingsGoal).where(SavingsGoal.id == gid, SavingsGoal.user_id == uid(c)))
    if not goal: await c.answer("Goal မတွေ့ပါ။", show_alert=True); return
    await state.clear(); await state.update_data(goal_id=gid)
    await ask(c.message, state, f"{goal.title} အတွက် ထည့်မည့်ငွေပမာဏ ({goal.currency})", Flow.goal_contribution)
    await c.answer()


@router.message(Flow.goal_contribution)
async def goal_contribution(m: Message, state: FSMContext, session):
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    data = await state.get_data()
    goal = await contribute_savings_goal(session, uid(m), data["goal_id"], amount)
    await state.clear()
    await m.answer("Goal မတွေ့ပါ။" if not goal else f"✅ {goal.title}: {goal.saved_amount:,.2f}/{goal.target_amount:,.2f} {goal.currency}", reply_markup=menu())


@router.message(F.text == "🗂 Categories")
async def category_menu(m: Message, session):
    rows = list(await session.scalars(select(Category).where(Category.user_id == uid(m)).order_by(Category.kind, Category.id)))
    body = "\n".join(f"{'Expense' if r.kind == 'expense' else 'Income'} · {r.name}" for r in rows) or "Category မရှိသေးပါ။"
    buttons = [[("➕ Expense Category", "category:add:expense"), ("➕ Income Category", "category:add:income")]]
    buttons += [[("🗑 ဖျက်ရန်", "category:delete:choose")], [("⬅️ Main Menu", "nav:home")]]
    await m.answer("🗂 Categories\n" + body, reply_markup=inline(buttons))


@router.callback_query(F.data.startswith("category:add:"))
async def category_add(c: CallbackQuery, state: FSMContext):
    kind = c.data.rsplit(":", 1)[1]
    if kind not in ("expense", "income"): await c.answer("Invalid", show_alert=True); return
    await state.clear(); await state.update_data(category_kind=kind)
    await ask(c.message, state, "Category အမည်ထည့်ပါ။", Flow.category_name)
    await c.answer()


@router.message(Flow.category_name)
async def category_name(m: Message, state: FSMContext, session):
    data = await state.get_data()
    try: cat, created = await create_category(session, uid(m), data["category_kind"], m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    await state.clear()
    await m.answer(("✅ ထည့်ပြီးပါပြီ။ " if created else "ရှိပြီးသားပါ။ ") + cat.name, reply_markup=menu())


@router.callback_query(F.data == "category:delete:choose")
async def category_delete_choose(c: CallbackQuery, session):
    rows = list(await session.scalars(select(Category).where(Category.user_id == uid(c)).order_by(Category.id)))
    buttons = [[(f"{r.name} ({r.kind})", f"category:delete:{r.id}")] for r in rows]
    buttons += [[("Main Menu", "nav:home")]]
    await c.message.answer("ဖယ်ရှားမည့် Category ရွေးပါ။", reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data.startswith("category:delete:"))
async def category_delete(c: CallbackQuery, session):
    tail = c.data.rsplit(":", 1)[1]
    if tail == "choose": return
    if not tail.isdigit(): await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Category).where(Category.id == int(tail), Category.user_id == uid(c)))
    if not row: await c.answer("Category မတွေ့ပါ။", show_alert=True); return
    await session.delete(row); await session.commit()
    await c.answer("Category ဖယ်ရှားပြီးပါပြီ။")
    await c.message.answer("ယခင် Transaction များ မဖျက်ပါ။", reply_markup=menu())


@router.message(F.text == "📊 Reports")
async def reports_menu(m: Message):
    await m.answer("📊 Reports", reply_markup=inline([
        [("📈 Dashboard", "report:dashboard"), ("📊 Analytics", "report:analytics")],
        [("📤 Excel Export", "report:export"), ("📅 Date Range Export", "report:range")],
        [("⬅️ Main Menu", "nav:home")],
    ]))


@router.callback_query(F.data.startswith("report:"))
async def report_action(c: CallbackQuery, session, settings, state: FSMContext):
    action = c.data.split(":")[1]
    if action == "dashboard":
        rows = await lifetime_summary(session, uid(c))
        totals = {(k, cur): v or 0 for k, cur, v in rows}
        parts = ["📈 Lifetime Dashboard"]
        for cur in ("MMK", "THB"):
            inc, exp = totals.get(("income", cur), 0), totals.get(("expense", cur), 0)
            if inc or exp: parts.append(f"{cur} · Income {inc:,.2f} · Expense {exp:,.2f} · Net {inc-exp:,.2f}")
        if len(parts) == 1: parts.append("မှတ်တမ်းမရှိသေးပါ။")
        await c.message.answer("\n".join(parts), reply_markup=home_kb())
    elif action == "analytics":
        now = datetime.now(settings.timezone)
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(year=start.year+1, month=1) if start.month == 12 else start.replace(month=start.month+1)
        rows = await category_summary(session, uid(c), start, end)
        parts = [f"📊 {now:%Y-%m} Analytics"]
        parts += [f"{kind} · {category}: {amount:,.2f} {currency}" for kind, currency, category, amount in rows]
        await c.message.answer("\n".join(parts) if rows else "ဒီလ Analytics မရှိသေးပါ။", reply_markup=home_kb())
    elif action == "range":
        await state.clear()
        await state.set_state(Flow.export_range)
        await c.message.answer("ရက်စွဲ ၂ ခုကို YYYY-MM-DD YYYY-MM-DD ပုံစံဖြင့် ထည့်ပါ။ ဥပမာ 2026-12-01 2026-12-05")
    elif action == "export":
        items = await get_user_transactions(session, uid(c), 10000)
        if not items: await c.message.answer("Export လုပ်ရန် မှတ်တမ်းမရှိသေးပါ။")
        else:
            output = excel_file(items, settings.timezone)
            await c.message.answer_document(BufferedInputFile(output.read(), filename="my_expenses.xlsx"), caption=f"{len(items)} records")
    await c.answer()



@router.message(Flow.export_range)
async def export_range_run(m: Message, state: FSMContext, session, settings):
    parts = (m.text or "").split()
    if len(parts) != 2:
        await m.answer("YYYY-MM-DD YYYY-MM-DD ပုံစံဖြင့် ရက်စွဲ ၂ ခု ထည့်ပါ။")
        return
    try:
        start_date = datetime.strptime(parts[0], "%Y-%m-%d").date()
        end_date = datetime.strptime(parts[1], "%Y-%m-%d").date()
    except ValueError:
        await m.answer("ရက်စွဲပုံစံ မှားနေပါတယ်။ YYYY-MM-DD ကိုသုံးပါ။")
        return
    if end_date < start_date:
        await m.answer("End date သည် Start date ထက် နောက်မကျရပါ။")
        return
    start = datetime.combine(start_date, time.min, tzinfo=settings.timezone)
    end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=settings.timezone)
    rows = list(await session.scalars(select(Transaction).where(Transaction.user_id == uid(m), Transaction.created_at >= start, Transaction.created_at < end).order_by(Transaction.created_at)))
    await state.clear()
    if not rows:
        await m.answer("သတ်မှတ်ရက်အတွင်း မှတ်တမ်းမရှိပါ။", reply_markup=menu())
        return
    output = excel_file(rows, settings.timezone)
    await m.answer_document(BufferedInputFile(output.read(), filename="expense_date_range.xlsx"), caption=f"{len(rows)} records · {parts[0]} to {parts[1]}")
    await m.answer("ပင်မ Menu", reply_markup=menu())


@router.message(F.text == "⚙️ Settings")
async def settings_menu(m: Message, session):
    pref = await session.get(UserPreference, uid(m))
    enabled = pref.monthly_report_enabled if pref else False
    await m.answer(f"⚙️ Settings\nMonthly Report: {'ON' if enabled else 'OFF'}\nCurrency: MMK / THB ကို သီးခြားထားသည်။", reply_markup=inline([
        [("🔔 Monthly Report ON", "settings:monthly:on"), ("🔕 OFF", "settings:monthly:off")],
        [("🔐 Privacy", "settings:privacy"), ("📞 Support", "settings:support")],
        [("📜 Terms", "settings:terms")],
        [("⬅️ Main Menu", "nav:home")],
    ]))


@router.callback_query(F.data.startswith("settings:"))
async def settings_action(c: CallbackQuery, session):
    action = c.data.split(":")[1:]
    if action[0] == "monthly":
        pref = await session.get(UserPreference, uid(c))
        if pref is None: pref = UserPreference(user_id=uid(c)); session.add(pref)
        pref.monthly_report_enabled = action[1] == "on"
        await session.commit()
        text = "Monthly Report " + ("ဖွင့်ပြီးပါပြီ။ လစဉ် ၁ ရက်နေ့တွင် ပို့ပေးပါမည်။" if pref.monthly_report_enabled else "ပိတ်ပြီးပါပြီ။")
    elif action[0] == "privacy":
        text = "Privacy: ကိုယ်ပိုင်စာရင်းများကို Telegram User ID ဖြင့် ခွဲထားသည်။ Data Export/Deletion အတွက် Admin ကို ဆက်သွယ်ပါ။"
    elif action[0] == "terms":
        text = "Terms: ဤ Bot သည် ကိုယ်ပိုင်စာရင်းကိရိယာသာဖြစ်ပြီး Financial, Tax သို့မဟုတ် Legal Advice မဟုတ်ပါ။"
    else:
        text = "Support အတွက် Bot Admin ကို ဆက်သွယ်ပါ။"
    await c.message.answer(text, reply_markup=home_kb())
    await c.answer()


@router.message(F.text == "🧾 Receipts")
async def receipts_menu(m: Message, session):
    rows = list(await session.scalars(select(Receipt).where(Receipt.user_id == uid(m)).order_by(Receipt.id.desc()).limit(10)))
    buttons = [[(f"🧾 Receipt #{r.id}", f"receipt:{r.id}")] for r in rows]
    buttons += [[("⬅️ Main Menu", "nav:home")]]
    await m.answer("ဓာတ်ပုံပို့ပါက Receipt အဖြစ် သိမ်းဆည်းပေးပါမည်။\n" + (f"နောက်ဆုံး {len(rows)} ခု ရှိသည်။" if rows else "Receipt မရှိသေးပါ။"), reply_markup=inline(buttons))


@router.callback_query(F.data.startswith("receipt:"))
async def receipt_view(c: CallbackQuery, session):
    try: rid = int(c.data.split(":")[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Receipt).where(Receipt.id == rid, Receipt.user_id == uid(c)))
    if not row: await c.answer("Receipt မတွေ့ပါ။", show_alert=True); return
    await c.message.answer_photo(row.telegram_file_id, caption=f"Receipt #{row.id}\n{row.caption}")
    await c.answer()


@router.message(F.text == "🔎 Search")
async def search_begin(m: Message, state: FSMContext):
    await ask(m, state, "ရှာဖွေမည့် စကားလုံးထည့်ပါ။", Flow.search_term)


@router.message(Flow.search_term)
async def search_run(m: Message, state: FSMContext, session):
    term = (m.text or "").strip()
    await state.clear()
    if not term: await m.answer("ရှာဖွေမည့်စာသား မရှိပါ။"); return
    from app.services import search_transactions
    rows = await search_transactions(session, uid(m), term)
    if not rows: await m.answer("ကိုက်ညီသောစာရင်း မတွေ့ပါ။", reply_markup=menu()); return
    buttons = [[(f"#{r.id} {r.amount:,.0f} {r.currency}", f"tx:detail:{r.id}")] for r in rows]
    await m.answer("\n".join(f"#{r.id} {r.kind} · {r.category} · {r.amount:,.2f} {r.currency}" for r in rows), reply_markup=inline(buttons + [[("Main Menu", "nav:home")]]))


@router.callback_query(F.data.startswith("tx:detail:"))
async def transaction_detail(c: CallbackQuery, session):
    try: tid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Transaction).where(Transaction.id == tid, Transaction.user_id == uid(c)))
    if not row: await c.answer("မှတ်တမ်းမတွေ့ပါ။", show_alert=True); return
    await c.message.answer(f"#{row.id} {row.kind}\n{row.amount:,.2f} {row.currency}\n{row.category}\n{row.note or '-'}\n{row.created_at}", reply_markup=inline([[("✏️ Edit", f"tx:edit:{row.id}"), ("🗑 Delete", f"tx:delete:{row.id}")], [("Main Menu", "nav:home")]]))
    await c.answer()



@router.callback_query(F.data.startswith("tx:edit:"))
async def transaction_edit_start(c: CallbackQuery, session, state: FSMContext):
    try:
        tid = int(c.data.rsplit(":", 1)[1])
    except ValueError:
        await c.answer("Invalid", show_alert=True)
        return
    row = await session.scalar(select(Transaction).where(Transaction.id == tid, Transaction.user_id == uid(c)))
    if not row:
        await c.answer("မှတ်တမ်းမတွေ့ပါ။", show_alert=True)
        return
    await state.clear()
    await state.update_data(transaction_id=row.id)
    await state.set_state(EditTransaction.amount)
    await c.message.answer(f"#{row.id} ပမာဏအသစ်ထည့်ပါ။")
    await c.answer()

@router.callback_query(F.data.startswith("tx:delete:"))
async def transaction_delete_prompt(c: CallbackQuery, session):
    try: tid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Transaction).where(Transaction.id == tid, Transaction.user_id == uid(c)))
    if not row: await c.answer("မှတ်တမ်းမတွေ့ပါ။", show_alert=True); return
    await c.message.answer(f"#{tid} ကို ဖျက်ရန် သေချာပါသလား။", reply_markup=inline([[("အတည်ပြုဖျက်မယ်", f"tx:deleteconfirm:{tid}"), ("မဖျက်တော့ပါ", "tx:deletecancel")]]))
    await c.answer()


@router.callback_query(F.data == "tx:deletecancel")
async def transaction_delete_cancel(c: CallbackQuery):
    await c.answer("ပယ်ဖျက်ပြီးပါပြီ။")


@router.callback_query(F.data.startswith("tx:deleteconfirm:"))
async def transaction_delete_confirm(c: CallbackQuery, session):
    try: tid = int(c.data.rsplit(":", 1)[1])
    except ValueError: await c.answer("Invalid", show_alert=True); return
    row = await session.scalar(select(Transaction).where(Transaction.id == tid, Transaction.user_id == uid(c)))
    if not row: await c.answer("မှတ်တမ်းမတွေ့ပါ။", show_alert=True); return
    await session.delete(row); await session.commit()
    await c.message.answer("🗑 မှတ်တမ်းဖျက်ပြီးပါပြီ။")
    await c.answer()


@router.message(F.text == "📋 မှတ်တမ်း")
async def history_buttons(m: Message, session):
    rows = await get_user_transactions(session, uid(m), 20)
    if not rows: await m.answer("မှတ်တမ်းမရှိသေးပါ။", reply_markup=menu()); return
    buttons = [[(f"#{r.id} {r.amount:,.0f} {r.currency} · {r.category[:16]}", f"tx:detail:{r.id}")] for r in rows]
    await m.answer("📋 နောက်ဆုံးမှတ်တမ်း ၂၀ ခု — ပြင်/ဖျက်ရန် တစ်ခုရွေးပါ။", reply_markup=inline(buttons + [[("⬅️ Main Menu", "nav:home")]]))


@router.message(F.text == "🛠 Admin Panel")
async def admin_button_entry(m: Message, session, settings):
    if uid(m) not in settings.admin_user_ids:
        await m.answer("Admin only")
        return
    total_users = await session.scalar(select(func.count()).select_from(User)) or 0
    paid_users = await session.scalar(select(func.count()).select_from(Entitlement).where(Entitlement.plan != "free")) or 0
    active_plans = await session.scalar(select(func.count()).select_from(MembershipPlan).where(MembershipPlan.active.is_(True))) or 0
    await m.answer(
        f"🛠 Admin Dashboard\\nTotal Users: {total_users}\\nPaid Memberships: {paid_users}\\nActive Plans: {active_plans}",
        reply_markup=inline([[("📦 Plan Catalog", "admin:plans"), ("💲 Set Plan Price", "admin:price")],
                             [("🎟 Grant Plan", "admin:grant")],
                             [("👥 Users", "admin:users"), ("💳 Payments", "admin:payments")]])
    )



@router.callback_query(F.data == "admin:users")
async def admin_users(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    total = await session.scalar(select(func.count()).select_from(User)) or 0
    rows = list(await session.scalars(select(User).order_by(User.created_at.desc()).limit(10)))
    lines = [f"👥 User Management — {total} users", ""]
    for user in rows:
        ent = await session.get(Entitlement, user.id)
        plan = effective_plan(ent)
        lines.append(f"• {user.first_name or 'User'} — {user.id} — {plan.upper()}")
    await c.message.answer("\\n".join(lines), reply_markup=inline([
        [("🔎 Search User by Telegram ID", "admin:usersearch")],
        [("⬅️ Admin Dashboard", "admin:home")],
    ]))
    await c.answer()


@router.callback_query(F.data == "admin:usersearch")
async def admin_user_search_start(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    await state.clear()
    await ask(c.message, state, "ရှာဖွေမည့် User ၏ Telegram ID ထည့်ပါ။", Flow.admin_user_search)
    await c.answer()


@router.message(Flow.admin_user_search)
async def admin_user_search(m: Message, state: FSMContext, settings, session):
    if uid(m) not in settings.admin_user_ids:
        await state.clear(); await m.answer("Admin only"); return
    raw = (m.text or "").strip()
    if not raw.isdigit():
        await m.answer("Telegram ID ကို ကိန်းဂဏန်းဖြင့် ထည့်ပါ။"); return
    target = int(raw)
    user = await session.get(User, target)
    if user is None:
        await m.answer("User မတွေ့ပါ။"); return
    ent = await session.get(Entitlement, target)
    plan = effective_plan(ent)
    expiry = ent.expires_at if ent else None
    await state.clear()
    await m.answer(
        f"👤 User Details\\nName: {user.first_name}\\nTelegram ID: {user.id}\\nPlan: {plan.upper()}\\nExpiry: {expiry or '—'}",
        reply_markup=inline([
            [("🎟 Grant / Change Plan", "admin:grant")],
            [("➕ Extend Membership", f"admin:extend:{user.id}")],
            [("⛔ Revoke Membership", f"admin:revoke:{user.id}")],
            [("⬅️ Admin Dashboard", "admin:home")],
        ])
    )


@router.callback_query(F.data == "admin:payments")
async def admin_payment_history(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    total = await session.scalar(select(func.count()).select_from(MembershipOrder)) or 0
    orders = list(await session.scalars(select(MembershipOrder).order_by(MembershipOrder.created_at.desc()).limit(10)))
    lines = [f"💳 Payment History — {total} orders", ""]
    buttons = []
    for order in orders:
        lines.append(
            f"#{order.id} · User {order.user_id} · {order.plan_code.upper()} {order.term}m · "
            f"{order.amount} {order.currency} · {order.status.upper()}"
        )
        buttons.append([(f"Order #{order.id} · {order.status}", f"admin:order:{order.id}")])
    if not orders:
        lines.append("Payment မှတ်တမ်း မရှိသေးပါ။")
    buttons.append([("⬅️ Admin Dashboard", "admin:home")])
    await c.message.answer("\\n".join(lines), reply_markup=inline(buttons))
    await c.answer()

@router.callback_query(F.data == "admin:home")
async def admin_home(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    total_users = await session.scalar(select(func.count()).select_from(User)) or 0
    paid_users = await session.scalar(select(func.count()).select_from(Entitlement).where(Entitlement.plan.in_(("plus", "pro", "family")))) or 0
    active_plans = await session.scalar(select(func.count()).select_from(MembershipPlan).where(MembershipPlan.active.is_(True))) or 0
    active_prices = await session.scalar(select(func.count()).select_from(PlanPrice).where(PlanPrice.active.is_(True))) or 0
    await c.message.answer(
        f"🛠 Admin Dashboard\nTotal Users: {total_users}\nPaid Memberships: {paid_users}\nActive Plans: {active_plans}\nActive Prices: {active_prices}",
        reply_markup=inline([
            [("💲 Set Plan Price", "admin:price"), ("🎟 Grant Plan", "admin:grant")],
            [("📦 Plan Catalog", "admin:plans")],
            [("👥 Users", "admin:users"), ("💳 Payments", "admin:payments")],
            [("⬅️ Main Menu", "nav:home")],
        ])
    )
    await c.answer()


@router.callback_query(F.data == "admin:plans")
async def admin_plans(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    rows = list(await session.scalars(select(MembershipPlan).order_by(MembershipPlan.sort_order, MembershipPlan.code)))
    lines = ["📦 Membership Plan Catalog"]
    buttons = []
    for row in rows:
        lines.append(f"• {row.name} ({row.code}) — {'Active' if row.active else 'Inactive'}")
        buttons.append([(f"✏️ {row.name}", f"admin:planedit:{row.code}"),
                        (f"{'ပိတ်ရန်' if row.active else 'ဖွင့်ရန်'}", f"admin:plantoggle:{row.code}")])
    buttons += [[("➕ Create Plan", "admin:plancreate")],
                [("⬅️ Admin Dashboard", "admin:home")]]
    await c.message.answer("\\n".join(lines), reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data.startswith("admin:planedit:"))
async def admin_plan_edit_start(c: CallbackQuery, state: FSMContext, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    code = c.data.rsplit(":", 1)[1]
    row = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == code))
    if row is None:
        await c.answer("Plan မတွေ့ပါ။", show_alert=True); return
    await state.clear()
    await state.update_data(edit_plan_code=code)
    await ask(c.message, state, f"Plan အမည်အသစ် ထည့်ပါ။ လက်ရှိ: {row.name}", Flow.admin_plan_name)
    await c.answer()


@router.callback_query(F.data == "admin:plancreate")
async def admin_plan_create_start(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    await state.clear()
    await ask(c.message, state, "Plan code ထည့်ပါ။ (ဥပမာ: student)", Flow.admin_plan_code)
    await c.answer()


@router.message(Flow.admin_plan_code)
async def admin_plan_create_code(m: Message, state: FSMContext, settings, session):
    if uid(m) not in settings.admin_user_ids:
        await state.clear(); await m.answer("Admin only"); return
    code = (m.text or "").strip().lower()
    import re
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,15}", code) or code in {"free", "plus", "pro", "family"}:
        await m.answer("Code ကို အင်္ဂလိပ်စာလုံးနဲ့ စပြီး 2-16 လုံး ထည့်ပါ။ ရှိပြီးသား Plan Code မသုံးပါနဲ့။"); return
    exists = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == code))
    if exists:
        await m.answer("ဒီ Plan Code ရှိပြီးသားပါ။"); return
    await state.update_data(new_plan_code=code)
    await ask(m, state, "Plan အမည် ထည့်ပါ။", Flow.admin_plan_name)


@router.message(Flow.admin_plan_name)
async def admin_plan_create_name(m: Message, state: FSMContext, settings):
    if uid(m) not in settings.admin_user_ids:
        await state.clear(); await m.answer("Admin only"); return
    name = (m.text or "").strip()
    if not name or len(name) > 64:
        await m.answer("Plan အမည် 1-64 လုံး ထည့်ပါ။"); return
    data = await state.get_data()
    if data.get("edit_plan_code"):
        await state.update_data(edit_plan_name=name)
        await ask(m, state, "Plan Description အသစ် ထည့်ပါ။", Flow.admin_plan_description)
    else:
        await state.update_data(new_plan_name=name)
        await ask(m, state, "Plan Description ထည့်ပါ။", Flow.admin_plan_description)


@router.message(Flow.admin_plan_description)
async def admin_plan_create_description(m: Message, state: FSMContext, settings, session):
    if uid(m) not in settings.admin_user_ids:
        await state.clear(); await m.answer("Admin only"); return
    description = (m.text or "").strip()
    if len(description) > 500:
        await m.answer("Description ကို 500 လုံးအောက် ထည့်ပါ။"); return
    data = await state.get_data()
    if data.get("edit_plan_code"):
        row = await session.scalar(select(MembershipPlan).where(MembershipPlan.code == data["edit_plan_code"]))
        if row is None:
            await state.clear(); await m.answer("Plan မတွေ့ပါ။"); return
        row.name = data["edit_plan_name"]
        row.description = description
        await session.commit()
        await state.clear()
        await m.answer(f"✅ Plan {row.code} ကို ပြင်ဆင်ပြီးပါပြီ။", reply_markup=menu(True))
    else:
        row = MembershipPlan(code=data["new_plan_code"], name=data["new_plan_name"],
                             description=description, features={}, active=True,
                             sort_order=10)
        session.add(row)
        await session.commit()
        await state.clear()
        await m.answer(f"✅ Plan {row.name} ဖန်တီးပြီးပါပြီ။ ဈေးနှုန်းနဲ့ Feature များကို Admin မှ ဆက်လက်သတ်မှတ်နိုင်ပါသည်။", reply_markup=menu(True))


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


@router.callback_query(F.data == "admin:price")
async def admin_price_start(c: CallbackQuery, state: FSMContext, settings, session):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    await state.clear()
    plans = list(await session.scalars(select(MembershipPlan).where(MembershipPlan.active.is_(True)).order_by(MembershipPlan.sort_order)))
    buttons = [[(p.name, f"priceplan:{p.code}")] for p in plans if p.code != "free"]
    buttons += [[("Cancel", "flow:cancel")]]
    await c.message.answer("Plan ရွေးပါ။", reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data.startswith("priceplan:"))
async def admin_price_plan(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    await state.update_data(plan=c.data.split(":")[1])
    await c.message.answer("Term ရွေးပါ။", reply_markup=inline([[("1 Month", "priceterm:1"), ("3 Months", "priceterm:3")], [("6 Months", "priceterm:6"), ("12 Months", "priceterm:12")]]))
    await c.answer()


@router.callback_query(F.data.startswith("priceterm:"))
async def admin_price_term(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    await state.update_data(term=c.data.split(":")[1])
    await c.message.answer("Telegram Digital Membership အတွက် Telegram Stars (XTR) ဈေးနှုန်းသာ သတ်မှတ်နိုင်ပါတယ်။", reply_markup=inline([[("⭐ Telegram Stars (XTR)", "pricecurrency:XTR")], [("❌ Cancel", "flow:cancel")]]))
    await c.answer()


@router.callback_query(F.data.startswith("pricecurrency:"))
async def admin_price_currency(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    currency = c.data.split(":")[1]
    if currency != "XTR":
        await c.answer("Membership ကို Telegram Stars (XTR) ဖြင့်သာ ရောင်းချနိုင်ပါသည်။", show_alert=True)
        return
    await state.update_data(currency=currency)
    await ask(c.message, state, "Telegram Stars ဈေးနှုန်း (အပေါင်းကိန်းပြည့်) ထည့်ပါ။", Flow.price_amount)
    await c.answer()


@router.message(Flow.price_amount)
async def admin_price_amount(m: Message, state: FSMContext, session, settings):
    if uid(m) not in settings.admin_user_ids: await state.clear(); await m.answer("Admin only"); return
    try: amount = parse_amount(m.text or "")
    except ValueError as e: await m.answer(str(e)); return
    d = await state.get_data()
    if d["currency"] == "XTR" and (amount <= 0 or amount != amount.to_integral_value()):
        await m.answer("Telegram Stars ဈေးနှုန်းကို အပေါင်းကိန်းပြည့်သာ ထည့်နိုင်ပါတယ်။")
        return
    row = await session.scalar(select(PlanPrice).where(PlanPrice.plan == d["plan"], PlanPrice.term == d["term"], PlanPrice.currency == d["currency"]))
    if row is None: row = PlanPrice(plan=d["plan"], term=d["term"], currency=d["currency"], amount=amount); session.add(row)
    else: row.amount = amount; row.active = True
    await session.commit(); await state.clear()
    await m.answer(f"✅ Price Set: {d['plan']} {d['term']} {amount:,.2f} {d['currency']}", reply_markup=menu())


@router.callback_query(F.data == "admin:grant")
async def admin_grant_start(c: CallbackQuery, state: FSMContext, settings):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    await state.clear()
    await ask(c.message, state, "Plan ပေးမည့် User Telegram ID ထည့်ပါ။", Flow.grant_user)
    await c.answer()


@router.message(Flow.grant_user)
async def admin_grant_user(m: Message, state: FSMContext, settings, session):
    if uid(m) not in settings.admin_user_ids: await state.clear(); await m.answer("Admin only"); return
    raw = (m.text or "").strip()
    if not raw.isdigit(): await m.answer("Telegram ID ကိန်းဂဏန်းထည့်ပါ။"); return
    await state.update_data(target_user=int(raw))
    plans = list(await session.scalars(select(MembershipPlan).where(MembershipPlan.active.is_(True)).order_by(MembershipPlan.sort_order)))
    buttons = [[(p.name, f"grantplan:{p.code}")] for p in plans]
    await m.answer("Plan ရွေးပါ။", reply_markup=inline(buttons))
    await state.set_state(Flow.grant_plan)


@router.callback_query(F.data.startswith("grantplan:"))
async def admin_grant_plan(c: CallbackQuery, state: FSMContext, settings, session):
    if uid(c) not in settings.admin_user_ids: await c.answer("Admin only", show_alert=True); return
    plan = c.data.split(":")[1]
    if not await session.scalar(select(MembershipPlan).where(MembershipPlan.code == plan, MembershipPlan.active.is_(True))): await c.answer("Invalid", show_alert=True); return
    await state.update_data(plan=plan)
    if plan == "free":
        await finish_grant(c.message, state, c.from_user.id, None, session)
    else:
        await ask(c.message, state, "Membership သက်တမ်းရက် အရေအတွက်ထည့်ပါ။", Flow.grant_days)
    await c.answer()


async def finish_grant(message, state, admin_id, days, session):
    data = await state.get_data()
    target = data["target_user"]
    plan = data["plan"]
    await register_user(session, target, "Telegram User")
    ent = await session.get(Entitlement, target)
    if ent is None:
        ent = Entitlement(user_id=target)
        session.add(ent)
    ent.plan = plan
    ent.expires_at = datetime.now(timezone.utc) + timedelta(days=days) if days else None
    ent.granted_by = admin_id
    await session.commit()
    await state.clear()
    await message.answer(f"✅ User {target} ကို {plan.upper()} Grant လုပ်ပြီးပါပြီ။")

@router.message(Flow.grant_days)
async def admin_grant_days(m: Message, state: FSMContext, session, settings):
    if uid(m) not in settings.admin_user_ids: await state.clear(); await m.answer("Admin only"); return
    raw = (m.text or "").strip()
    if not raw.isdigit() or int(raw) < 1 or int(raw) > 36500: await m.answer("1 မှ 36500 အတွင်း ရက်အရေအတွက်ထည့်ပါ။"); return
    data = await state.get_data()
    await register_user(session, data["target_user"], "Telegram User")
    ent = await session.get(Entitlement, data["target_user"])
    if ent is None: ent = Entitlement(user_id=data["target_user"]); session.add(ent)
    ent.plan = data["plan"]
    ent.expires_at = datetime.now(timezone.utc) + timedelta(days=int(raw))
    ent.granted_by = uid(m)
    await session.commit(); await state.clear()
    await m.answer(f"✅ User {data['target_user']} ကို {data['plan'].upper()} {raw} days Grant လုပ်ပြီးပါပြီ။", reply_markup=menu())


# Membership administration: extend/revoke individual access and inspect/refund Stars orders.
@router.callback_query(F.data.startswith("admin:extend:"))
async def admin_extend_start(c: CallbackQuery, state: FSMContext, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("User ID မမှန်ပါ။", show_alert=True); return
    target = int(raw)
    user = await session.get(User, target)
    if user is None:
        await c.answer("User မတွေ့ပါ။", show_alert=True); return
    ent = await session.get(Entitlement, target)
    if ent is None or effective_plan(ent) == "free":
        await c.answer("Paid Membership မရှိပါ။ Grant ကို အသုံးပြုပါ။", show_alert=True); return
    if ent.expires_at is None:
        await c.answer("ဤ Membership သည် Expiry မရှိပါ။ ရက်တိုးခြင်းက သက်တမ်းကို လျော့စေနိုင်သောကြောင့် မပြောင်းထားပါ။", show_alert=True); return
    await state.clear()
    await state.update_data(extend_user_id=target)
    await ask(c.message, state, "Membership ကို ဘယ်နှရက် တိုးပေးမလဲ။ (1–36500)", Flow.admin_extend_days)
    await c.answer()


@router.message(Flow.admin_extend_days)
async def admin_extend_days(m: Message, state: FSMContext, settings, session):
    if uid(m) not in settings.admin_user_ids:
        await state.clear(); await m.answer("Admin only"); return
    raw = (m.text or "").strip()
    if not raw.isdigit() or not 1 <= int(raw) <= 36500:
        await m.answer("1 မှ 36500 အတွင်း ရက်အရေအတွက်ထည့်ပါ။"); return
    data = await state.get_data()
    target = data.get("extend_user_id")
    ent = await session.get(Entitlement, target)
    if ent is None or effective_plan(ent) == "free":
        await state.clear(); await m.answer("Paid Membership မရှိတော့ပါ။"); return
    now = datetime.now(timezone.utc)
    expiry = ent.expires_at
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    base = expiry if expiry and expiry > now else now
    ent.expires_at = base + timedelta(days=int(raw))
    ent.granted_by = uid(m)
    await session.commit()
    await state.clear()
    await m.answer(f"✅ User {target} ၏ {ent.plan.upper()} Membership ကို {raw} ရက် တိုးပြီးပါပြီ။\\nExpiry: {ent.expires_at:%Y-%m-%d}", reply_markup=menu(True))


@router.callback_query(F.data.startswith("admin:revoke:"))
async def admin_revoke_start(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("User ID မမှန်ပါ။", show_alert=True); return
    target = int(raw)
    ent = await session.get(Entitlement, target)
    if ent is None or effective_plan(ent) == "free":
        await c.answer("Paid Membership မရှိပါ။", show_alert=True); return
    await c.message.answer(
        f"User {target} ၏ {ent.plan.upper()} Membership ကို ပယ်ဖျက်ရန် သေချာပါသလား။",
        reply_markup=inline([[( "အတည်ပြု ပယ်ဖျက်ရန်", f"admin:revokeconfirm:{target}")], [("Cancel", "admin:users")]])
    )
    await c.answer()


@router.callback_query(F.data.startswith("admin:revokeconfirm:"))
async def admin_revoke_confirm(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("User ID မမှန်ပါ။", show_alert=True); return
    target = int(raw)
    ent = await session.get(Entitlement, target)
    if ent is None:
        await c.answer("Membership မတွေ့ပါ။", show_alert=True); return
    ent.plan = "free"
    ent.expires_at = None
    ent.granted_by = uid(c)
    await session.commit()
    await c.message.answer(f"✅ User {target} Membership ကို Free သို့ ပြန်သတ်မှတ်ပြီးပါပြီ။")
    await c.answer("Revoked")


@router.callback_query(F.data.startswith("admin:order:"))
async def admin_order_detail(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("Order ID မမှန်ပါ။", show_alert=True); return
    order = await session.get(MembershipOrder, int(raw))
    if order is None:
        await c.answer("Order မတွေ့ပါ။", show_alert=True); return
    body = (
        f"💳 Membership Order #{order.id}\\nUser: {order.user_id}\\n"
        f"Plan: {order.plan_code.upper()}\\nTerm: {order.term} months\\n"
        f"Amount: {order.amount} {order.currency}\\nStatus: {order.status.upper()}\\n"
        f"Created: {order.created_at}\\nPaid: {order.paid_at or '—'}\\n"
        f"Charge ID: {order.telegram_payment_charge_id or '—'}"
    )
    buttons = []
    if order.currency == "XTR" and order.status == "paid" and order.telegram_payment_charge_id:
        buttons.append([("⭐ Refund Stars", f"admin:refund:{order.id}")])
    buttons.append([("⬅️ Payment History", "admin:payments")])
    await c.message.answer(body, reply_markup=inline(buttons))
    await c.answer()


@router.callback_query(F.data.startswith("admin:refund:"))
async def admin_refund_start(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("Order ID မမှန်ပါ။", show_alert=True); return
    order = await session.get(MembershipOrder, int(raw))
    if order is None or order.currency != "XTR" or order.status != "paid" or not order.telegram_payment_charge_id:
        await c.answer("Refund လုပ်နိုင်သော Paid Stars Order မဟုတ်ပါ။", show_alert=True); return
    await c.message.answer(
        f"Order #{order.id} အတွက် {order.amount} Stars ကို User {order.user_id} ထံ Refund လုပ်ရန် အတည်ပြုပါ။",
        reply_markup=inline([[( "Refund အတည်ပြုရန်", f"admin:refundconfirm:{order.id}")], [("Cancel", f"admin:order:{order.id}")]])
    )
    await c.answer()


@router.callback_query(F.data.startswith("admin:refundconfirm:"))
async def admin_refund_confirm(c: CallbackQuery, settings, session):
    if uid(c) not in settings.admin_user_ids:
        await c.answer("Admin only", show_alert=True); return
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("Order ID မမှန်ပါ။", show_alert=True); return
    order = await session.get(MembershipOrder, int(raw))
    if order is None or order.currency != "XTR" or order.status != "paid" or not order.telegram_payment_charge_id:
        await c.answer("Refund လုပ်နိုင်သော Paid Stars Order မဟုတ်ပါ။", show_alert=True); return
    try:
        await c.bot.refund_star_payment(
            user_id=order.user_id,
            telegram_payment_charge_id=order.telegram_payment_charge_id,
        )
    except Exception:
        await c.answer("Telegram Refund မအောင်မြင်ပါ။ Order ကို မပြောင်းထားပါ။", show_alert=True)
        return
    order.status = "refunded"
    await session.commit()
    await c.message.answer(
        f"✅ Order #{order.id} — {order.amount} Stars Refund အောင်မြင်ပါပြီ။\\n"
        "မှတ်ချက်: Membership သက်တမ်းကို အလိုအလျောက် မပြောင်းပါ။ လိုအပ်ပါက User Membership ကို သီးခြားစစ်ဆေးပါ။"
    )
    await c.answer("Refunded")


@router.message(F.text == "/paysupport")
async def membership_payment_support(m: Message, settings):
    text = (
        "💳 Membership Payment Support\\n"
        "Telegram Stars Payment, Invoice သို့မဟုတ် Refund ပြဿနာရှိပါက Admin ကို ဆက်သွယ်ပါ။\\n"
        "Telegram ID: " + str(uid(m))
    )
    await m.answer(text, reply_markup=menu(uid(m) in settings.admin_user_ids))
