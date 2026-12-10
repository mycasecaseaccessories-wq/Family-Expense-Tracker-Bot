from datetime import datetime, time, timedelta
from aiogram import F, Router
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from app.db import Category
from app.extended_db import Wallet
from app.keyboards import (category_keyboard, confirm_transaction_keyboard, currency_keyboard, flow_keyboard, main_menu)
from app.states import AddTransaction, ConfirmTransaction, EditTransaction
from app.plans import has_feature
from app.history_format import build_history_page
from app.extended_db import Entitlement
from app.services import (
    add_transaction, budget_progress, category_summary, contribute_savings_goal, create_category, create_savings_goal, delete_transaction, excel_file, get_transaction,
    get_user_budgets, get_user_savings_goals, get_user_transactions, get_user_transactions_page, lifetime_summary, parse_amount, register_user, remove_category, search_transactions, set_budget, summary, update_transaction,
)

router = Router()
router.message.filter(F.chat.type == "private")


class EnsureRegisteredMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Message, data: dict):
        if event.chat.type == "private" and event.from_user:
            await register_user(data["session"], event.from_user.id, event.from_user.first_name or "")
            raw = (event.text or "").strip()
            feature = None
            if raw.startswith("/analytics"): feature = "analytics"
            elif raw.startswith("/export"): feature = "excel_export"
            elif raw.startswith("/goal"): feature = "savings"
            if feature and event.from_user.id not in data["settings"].admin_user_ids:
                entitlement = await data["session"].get(Entitlement, event.from_user.id)
                if not has_feature(entitlement, feature):
                    await event.answer("ဤလုပ်ဆောင်ချက်ကို Plus / Lifetime Plan ဖြင့် အသုံးပြုနိုင်ပါတယ်။")
                    return None
        return await handler(event, data)


router.message.middleware(EnsureRegisteredMiddleware())


def uid(message: Message) -> int:
    return message.from_user.id


async def begin_add(message: Message, state: FSMContext, kind: str):
    await state.clear()
    await state.update_data(kind=kind)
    await state.set_state(AddTransaction.amount)
    label = "အသုံးစရိတ်" if kind == "expense" else "ဝင်ငွေ"
    await message.answer(f"{label} ပမာဏထည့်ပါ။ ဥပမာ - 5000", reply_markup=flow_keyboard())


@router.message(CommandStart())
async def start(message: Message, session):
    await message.answer(
        "မင်္ဂလာပါ 👋\nသင့်ကိုယ်ပိုင် ဝင်ငွေ/အသုံးစရိတ်ကို သီးသန့်မှတ်တမ်းတင်နိုင်ပါတယ်။\n\n"
        "အောက်ပါ Menu မှ လုပ်ဆောင်ချက်ကို ရွေးပါ။ /help ဖြင့် အသုံးပြုပုံကြည့်နိုင်ပါတယ်။",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "📘 အသုံးပြုပုံ\n"
        "➕ အသုံးစရိတ် / 💰 ဝင်ငွေ - စာရင်းအသစ်ထည့်ရန်\n"
        "/today - ဒီနေ့စာရင်း\n/month - လစဉ်စာရင်း\n"
        "/history - နောက်ဆုံးမှတ်တမ်း 20 ခု\n/categories - Category ကြည့်ရန်\n"
        "/edit ID - စာရင်းပြင်ရန်\n/delete ID - စာရင်းဖျက်ရန်\n"
        "/export - Excel ထုတ်ရန်\n"
        "/dashboard - စုစုပေါင်းငွေကြေးအခြေအနေ\n"
        "/analytics - လစဉ် Category ခွဲခြမ်းစိတ်ဖြာမှု\n"
        "/budget - Budget ကြည့်ရန်\n"
        "/budget MMK monthly 500000 - Budget သတ်မှတ်ရန်\n"
        "/search keyword - မှတ်တမ်းရှာရန်\n"
        "/goal - Savings Goals ကြည့်ရန်\n"
        "/goal add MMK 1000000 Emergency Fund - ရည်မှန်းချက်အသစ်\n"
        "/goal contribute 1 50000 - ငွေဖြည့်ရန်\n"
        "/category_add expense အမည် - Category အသစ်\n"
        "/category_delete expense အမည် - Category ဖယ်ရှားရန်\n"
        "/plans - Plan များနှင့် စျေးနှုန်းကြည့်ရန်\n"
        "/wallets, /recurring, /debt - အဆင့်မြင့်စီမံခန့်ခွဲမှု\n"
        "/cancel - လက်ရှိလုပ်ဆောင်မှုရပ်ရန်",
        reply_markup=main_menu(),
    )


@router.message(Command("cancel"))
@router.message(F.text == "❌ Cancel")
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("လုပ်ဆောင်မှုကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=main_menu())


@router.message(Command("add"))
@router.message(F.text == "➕ အသုံးစရိတ်")
async def begin_expense(message: Message, state: FSMContext):
    await begin_add(message, state, "expense")


@router.message(Command("income"))
@router.message(F.text == "💰 ဝင်ငွေ")
async def begin_income(message: Message, state: FSMContext):
    await begin_add(message, state, "income")


@router.message(AddTransaction.amount)
async def amount_step(message: Message, state: FSMContext):
    try:
        amount = parse_amount(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await state.update_data(amount=str(amount))
    await state.set_state(AddTransaction.currency)
    await message.answer("ငွေကြေးရွေးပါ။", reply_markup=currency_keyboard())


@router.message(AddTransaction.currency)
async def currency_step(message: Message, state: FSMContext, session, settings):
    currency = (message.text or "").strip().upper().replace("/", "")
    if currency not in ("MMK", "THB"):
        await message.answer("MMK သို့မဟုတ် THB ကိုသာ ရွေးပါ။")
        return
    await state.update_data(currency=currency, wallet_id=None)
    kind = (await state.get_data()).get("kind", "expense")
    entitlement = await session.get(Entitlement, uid(message))
    is_admin = uid(message) in settings.admin_user_ids
    if has_feature(entitlement, "wallets") or is_admin:
        wallets = list(await session.scalars(
            select(Wallet).where(Wallet.user_id == uid(message), Wallet.currency == currency).order_by(Wallet.id)
        ))
        if wallets:
            await state.set_state(AddTransaction.wallet)
            buttons = [
                [InlineKeyboardButton(text=f"{w.name} · #{w.id}", callback_data=f"txwallet:{w.id}")]
                for w in wallets
            ]
            buttons.append([InlineKeyboardButton(text="Wallet မချိတ်ဘဲ ဆက်လုပ်မယ်", callback_data="txwallet:none")])
            await message.answer("ဒီစာရင်းအတွက် Wallet ရွေးပါ။", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
            return
    await state.set_state(AddTransaction.category)
    rows = await session.scalars(
        select(Category.name).where(Category.user_id == uid(message), Category.kind == kind)
        .order_by(Category.id)
    )
    await message.answer(
        "Category ကို Button နဲ့ရွေးပါ။ မရှိသေးရင် ကိုယ်ပိုင်အမည်ကို ရိုက်ထည့်နိုင်ပါတယ်။",
        reply_markup=category_keyboard(list(rows)),
    )


@router.message(AddTransaction.category)
async def category_step(message: Message, state: FSMContext, session):
    category = (message.text or "").strip()
    if not category or len(category) > 64:
        await message.answer("Category အမည်ကို 1 မှ 64 လုံးအတွင်း ထည့်ပါ။")
        return
    await state.update_data(category=category)
    await state.set_state(AddTransaction.note)
    await message.answer("မှတ်ချက်ထည့်ပါ။ မလိုပါက - ဟု ရိုက်ပါ။", reply_markup=flow_keyboard())


@router.message(AddTransaction.note)
async def note_step(message: Message, state: FSMContext, session):
    data = await state.get_data()
    note = (message.text or "").strip()
    if note == "-":
        note = ""
    if len(note) > 500:
        await message.answer("မှတ်ချက်သည် စာလုံး 500 ထက် မကျော်ရပါ။")
        return
    await state.update_data(note=note)
    await state.set_state(ConfirmTransaction.confirm)
    kind_label = "အသုံးစရိတ်" if data.get("kind") == "expense" else "ဝင်ငွေ"
    await message.answer(
        "🧾 စာရင်းသိမ်းဆည်းမီ စစ်ဆေးပါ\n"
        f"အမျိုးအစား: {kind_label}\n"
        f"ပမာဏ: {data.get('amount')} {data.get('currency')}\n"
        f"Category: {data.get('category')}\n"
        f"မှတ်ချက်: {note or 'မရှိ'}",
        reply_markup=confirm_transaction_keyboard(),
    )


@router.message(Command("categories"))
@router.message(F.text == "🗂 Categories")
async def categories(message: Message, session):
    rows = await session.scalars(
        select(Category).where(Category.user_id == uid(message)).order_by(Category.kind, Category.id)
    )
    expenses, incomes = [], []
    for row in rows:
        (expenses if row.kind == "expense" else incomes).append(row.name)
    lines = ["📂 သင့် Category များ", "", "အသုံးစရိတ်", *(f"• {name}" for name in expenses), "", "ဝင်ငွေ", *(f"• {name}" for name in incomes)]
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Expense Category", callback_data="category:add:expense"),
         InlineKeyboardButton(text="➕ Income Category", callback_data="category:add:income")],
        [InlineKeyboardButton(text="🗑 Category ဖယ်ရှားရန်", callback_data="category:delete:choose")],
    ])
    await message.answer("\\n".join(lines), reply_markup=keyboard)


async def send_summary(message: Message, session, start: datetime, end: datetime, title: str):
    rows = await summary(session, uid(message), start, end)
    totals = {(kind, currency): amount or 0 for kind, currency, amount in rows}
    lines = [title]
    if not totals:
        lines.append("စာရင်းမရှိသေးပါ။")
    for kind in ("income", "expense"):
        for currency in ("MMK", "THB"):
            amount = totals.get((kind, currency))
            if amount is not None:
                label = "ဝင်ငွေ" if kind == "income" else "အသုံးစရိတ်"
                lines.append(f"{label}: {amount:,.2f} {currency}")
    await message.answer("\n".join(lines), reply_markup=main_menu())


@router.message(Command("today"))
@router.message(F.text == "📅 ဒီနေ့စာရင်း")
async def today(message: Message, session, settings):
    now = datetime.now(settings.timezone)
    start = datetime.combine(now.date(), time.min, tzinfo=settings.timezone)
    await send_summary(message, session, start, start + timedelta(days=1), "📅 ဒီနေ့စာရင်း")


@router.message(Command("month"))
@router.message(F.text == "🗓 လစဉ်စာရင်း")
async def month(message: Message, session, settings):
    now = datetime.now(settings.timezone)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    await send_summary(message, session, start, end, f"🗓 {now:%Y-%m} လစဉ်စာရင်း")


@router.message(Command("category_add"))
async def category_add_command(message: Message, session):
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3:
        await message.answer("အသုံးပြုပုံ: /category_add expense အစားအသောက်")
        return
    kind = parts[1].lower()
    try:
        category, created = await create_category(session, uid(message), kind, parts[2])
    except ValueError as exc:
        await message.answer(f"မမှန်ကန်ပါ။ {exc}")
        return
    await message.answer(
        ("✅ Category အသစ်ထည့်ပြီးပါပြီ။" if created else "ဒီ Category ရှိပြီးသားပါ။")
        + f"\n{category.name} ({category.kind})",
        reply_markup=main_menu(),
    )


@router.message(Command("category_delete"))
async def category_delete_command(message: Message, session):
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or parts[1].lower() not in ("expense", "income"):
        await message.answer("အသုံးပြုပုံ: /category_delete expense အစားအသောက်")
        return
    removed = await remove_category(session, uid(message), parts[1].lower(), parts[2])
    if removed:
        await message.answer(
            "🗑 Category ကို ဖယ်ရှားပြီးပါပြီ။ ယခင် Transaction မှတ်တမ်းများကို မဖျက်ပါ။",
            reply_markup=main_menu(),
        )
    else:
        await message.answer("သင့် Category စာရင်းထဲမှာ မတွေ့ပါ။")


@router.message(Command("dashboard"))
@router.message(F.text == "📈 Dashboard")
async def dashboard(message: Message, session):
    rows = await lifetime_summary(session, uid(message))
    totals = {(kind, currency): amount or 0 for kind, currency, amount in rows}
    lines = ["📈 ကိုယ်ပိုင်ငွေကြေး Dashboard", "", "📊 စုစုပေါင်းမှတ်တမ်း"]
    has_data = False
    for currency in ("MMK", "THB"):
        income = totals.get(("income", currency), 0)
        expense = totals.get(("expense", currency), 0)
        if income or expense:
            has_data = True
            balance = income - expense
            lines.extend([
                f"💰 ဝင်ငွေ: {income:,.2f} {currency}",
                f"💸 အသုံးစရိတ်: {expense:,.2f} {currency}",
                f"💵 လက်ကျန်: {balance:,.2f} {currency}",
                "",
            ])
    if not has_data:
        lines.append("စာရင်းမရှိသေးပါ။ အသုံးစရိတ် သို့မဟုတ် ဝင်ငွေ စတင်ထည့်နိုင်ပါတယ်။")
    lines.append("မှတ်ချက်: MMK နှင့် THB ကို သီးခြားတွက်ချက်ထားပြီး အလိုအလျောက် ငွေလဲမတွက်ပါ။")
    await message.answer("\n".join(lines), reply_markup=main_menu())



@router.message(Command("analytics"))
@router.message(F.text == "📊 Analytics")
async def analytics(message: Message, session, settings):
    now = datetime.now(settings.timezone)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    rows = await category_summary(session, uid(message), start, end)
    if not rows:
        await message.answer("ဒီလအတွက် Analytics မှတ်တမ်း မရှိသေးပါ။", reply_markup=main_menu())
        return
    lines = [f"📊 {now:%Y-%m} Category Analytics"]
    for kind in ("expense", "income"):
        label = "💸 အသုံးစရိတ်" if kind == "expense" else "💰 ဝင်ငွေ"
        matching = [row for row in rows if row[0] == kind]
        if matching:
            lines.extend(["", label])
            for _, currency, category, amount in matching[:10]:
                lines.append(f"• {category}: {amount:,.2f} {currency}")
    await message.answer("\n".join(lines), reply_markup=main_menu())


@router.message(Command("budget"))
@router.message(F.text == "🎯 Budget")
async def budget_command(message: Message, session, settings):
    raw = (message.text or "").strip()
    parts = raw.split()
    if len(parts) == 1 or raw == "🎯 Budget":
        budgets = await get_user_budgets(session, uid(message))
        if not budgets:
            await message.answer(
                "Budget မသတ်မှတ်ရသေးပါ။\n"
                "သတ်မှတ်ရန်: /budget MMK monthly 500000\n"
                "နေ့စဉ် Budget ဥပမာ: /budget THB daily 300"
            )
            return
        lines = ["🎯 သင့် Budget များ"]
        for item in budgets:
            label = "နေ့စဉ်" if item.period == "daily" else "လစဉ်"
            lines.append(f"• {label}: {item.limit_amount:,.2f} {item.currency}")
        lines.append("\nပြင်ရန်: /budget MMK monthly 500000")
        await message.answer("\n".join(lines), reply_markup=main_menu())
        return
    if len(parts) != 4:
        await message.answer("အသုံးပြုပုံ: /budget MMK monthly 500000")
        return
    currency, period = parts[1].upper(), parts[2].lower()
    try:
        amount = parse_amount(parts[3])
        item = await set_budget(session, uid(message), currency, period, amount)
    except ValueError as exc:
        await message.answer(f"မမှန်ကန်ပါ။ {exc}\nဥပမာ: /budget MMK monthly 500000")
        return
    label = "နေ့စဉ်" if item.period == "daily" else "လစဉ်"
    await message.answer(
        f"✅ {label} Budget သတ်မှတ်ပြီးပါပြီ: {item.limit_amount:,.2f} {item.currency}",
        reply_markup=main_menu(),
    )


@router.message(Command("goal"))
@router.message(F.text == "🐷 Savings")
async def savings_goal_command(message: Message, session):
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=3)
    if len(parts) == 1 or raw == "🐷 Savings" or (len(parts) == 2 and parts[1].lower() == "list"):
        goals = await get_user_savings_goals(session, uid(message))
        if not goals:
            await message.answer(
                "စုငွေရည်မှန်းချက် မရှိသေးပါ။\n"
                "အသစ်ထည့်ရန်: /goal add MMK 1000000 Emergency Fund\n"
                "ငွေဖြည့်ရန်: /goal contribute 1 50000"
            )
            return
        lines = ["🐷 သင့် Savings Goals"]
        for goal in goals:
            percent = goal.saved_amount / goal.target_amount * 100
            lines.append(
                f"#{goal.id} {goal.title}\n"
                f"{goal.saved_amount:,.2f} / {goal.target_amount:,.2f} {goal.currency} "
                f"({percent:.1f}%)"
            )
        lines.append("\nငွေဖြည့်ရန်: /goal contribute ID AMOUNT")
        await message.answer("\n".join(lines), reply_markup=main_menu())
        return
    if len(parts) == 4 and parts[1].lower() == "add":
        currency = parts[2].upper()
        try:
            amount = parse_amount(parts[3].split(maxsplit=1)[0])
            title = parts[3].split(maxsplit=1)[1]
            goal = await create_savings_goal(session, uid(message), title, currency, amount)
        except (ValueError, IndexError) as exc:
            await message.answer("အသုံးပြုပုံ: /goal add MMK 1000000 Emergency Fund\nCurrency: MMK သို့မဟုတ် THB")
            return
        await message.answer(
            f"✅ Savings Goal ဖန်တီးပြီးပါပြီ။\n#{goal.id} {goal.title} — "
            f"{goal.target_amount:,.2f} {goal.currency}",
            reply_markup=main_menu(),
        )
        return
    if len(parts) == 4 and parts[1].lower() == "contribute":
        if not parts[2].isdigit():
            await message.answer("အသုံးပြုပုံ: /goal contribute ID AMOUNT")
            return
        try:
            amount = parse_amount(parts[3])
            goal = await contribute_savings_goal(session, uid(message), int(parts[2]), amount)
        except ValueError as exc:
            await message.answer(str(exc))
            return
        if goal is None:
            await message.answer("သင့် Savings Goal ထဲမှာ ဒီ ID ကို မတွေ့ပါ။")
            return
        percent = goal.saved_amount / goal.target_amount * 100
        await message.answer(
            f"✅ ငွေဖြည့်ပြီးပါပြီ။\n{goal.title}: "
            f"{goal.saved_amount:,.2f} / {goal.target_amount:,.2f} {goal.currency} "
            f"({percent:.1f}%)",
            reply_markup=main_menu(),
        )
        return
    await message.answer(
        "အသုံးပြုပုံ:\n/goal\n/goal add MMK 1000000 Emergency Fund\n/goal contribute 1 50000"
    )


@router.message(Command("search"))
async def search_command(message: Message, session):
    raw = (message.text or "").strip()
    if raw == "🔎 Search":
        await message.answer("ရှာဖွေရန်: /search စားသောက်စရိတ်")
        return
    parts = raw.split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip():
        await message.answer("ရှာဖွေရန်: /search စားသောက်စရိတ်")
        return
    items = await search_transactions(session, uid(message), parts[1].strip(), 20)
    if not items:
        await message.answer("ကိုက်ညီတဲ့ မှတ်တမ်း မတွေ့ပါ။")
        return
    lines = [f"🔎 ရှာဖွေမှုရလဒ် ({len(items)})"]
    for item in items:
        label = "အသုံးစရိတ်" if item.kind == "expense" else "ဝင်ငွေ"
        lines.append(
            f"#{item.id} | {label} | {item.amount:,.2f} {item.currency} | "
            f"{item.category} | {item.note or '-'}"
        )
    await message.answer("\n".join(lines), reply_markup=main_menu())


async def render_history_page(target, session, settings, user_id: int, page: int, edit: bool = False):
    page_size = 5
    items, total = await get_user_transactions_page(
        session, user_id, limit=page_size, offset=max(0, page) * page_size
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    requested_page = max(0, page)
    page = min(requested_page, total_pages - 1)
    if page != requested_page:
        items, total = await get_user_transactions_page(
            session, user_id, limit=page_size, offset=page * page_size
        )
        total_pages = max(1, (total + page_size - 1) // page_size)

    body, button_rows, page, total_pages = build_history_page(
        items, settings.timezone, page, total, page_size
    )
    rows = [
        [InlineKeyboardButton(
            text=label, callback_data=f"history:detail:{transaction_id}:{page}"
        )]
        for label, transaction_id in button_rows
    ]
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="‹ Previous", callback_data=f"history:page:{page - 1}"
        ))
    if page + 1 < total_pages:
        navigation.append(InlineKeyboardButton(
            text="Next ›", callback_data=f"history:page:{page + 1}"
        ))
    if navigation:
        rows.append(navigation)
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows) if rows else None

    if edit:
        await target.edit_text(body, reply_markup=keyboard)
    else:
        await target.answer(body, reply_markup=keyboard or main_menu())


@router.message(Command("history"))
@router.message(F.text == "📋 မှတ်တမ်း")
async def history(message: Message, session, settings):
    await render_history_page(message, session, settings, uid(message), 0)


@router.callback_query(F.data.startswith("history:page:"))
async def history_page_callback(callback: CallbackQuery, session, settings):
    if not callback.message or callback.message.chat.type != "private":
        await callback.answer()
        return
    try:
        page = int(callback.data.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        await callback.answer("မမှန်ကန်သော စာမျက်နှာ။", show_alert=True)
        return
    await render_history_page(callback.message, session, settings, callback.from_user.id, page, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("history:detail:"))
async def history_detail_callback(callback: CallbackQuery, session):
    if not callback.message or callback.message.chat.type != "private":
        await callback.answer()
        return
    try:
        _, _, transaction_id, page = callback.data.split(":")
        item = await get_transaction(session, callback.from_user.id, int(transaction_id))
        page = max(0, int(page))
    except (ValueError, TypeError):
        item = None
        page = 0
    if item is None:
        await callback.answer("ဒီမှတ်တမ်းကို မတွေ့ပါ။", show_alert=True)
        return
    label = "အသုံးစရိတ်" if item.kind == "expense" else "ဝင်ငွေ"
    body = (
        f"🧾 မှတ်တမ်းအသေးစိတ် · #{item.id}\n"
        f"အမျိုးအစား: {label}\nပမာဏ: {item.amount:,.2f} {item.currency}\n"
        f"Category: {item.category}\nမှတ်ချက်: {item.note or 'မရှိ'}\n\n"
        f"ပြင်ရန်: /edit {item.id}\nဖျက်ရန်: /delete {item.id}"
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="‹ မှတ်တမ်းသို့ပြန်", callback_data=f"history:page:{page}")
    ]])
    await callback.message.edit_text(body, reply_markup=keyboard)
    await callback.answer()


@router.message(Command("edit"))
async def edit_start(message: Message, session, state: FSMContext):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("အသုံးပြုပုံ: /edit ID")
        return
    item = await get_transaction(session, uid(message), int(parts[1]))
    if item is None:
        await message.answer("ဒီ ID ကို သင့်စာရင်းထဲမှာ မတွေ့ပါ။")
        return
    await state.clear()
    await state.update_data(transaction_id=item.id)
    await state.set_state(EditTransaction.amount)
    await message.answer(f"#{item.id} ပမာဏအသစ်ထည့်ပါ။", reply_markup=flow_keyboard())


@router.message(EditTransaction.amount)
async def edit_amount_step(message: Message, state: FSMContext):
    try:
        amount = parse_amount(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await state.update_data(amount=str(amount))
    await state.set_state(EditTransaction.currency)
    await message.answer("ငွေကြေးအသစ်ထည့်ပါ။ MMK သို့မဟုတ် THB", reply_markup=flow_keyboard())


@router.message(EditTransaction.currency)
async def edit_currency_step(message: Message, state: FSMContext):
    currency = (message.text or "").strip().upper().replace("/", "")
    if currency not in ("MMK", "THB"):
        await message.answer("MMK သို့မဟုတ် THB ကိုသာ ရွေးပါ။")
        return
    await state.update_data(currency=currency)
    await state.set_state(EditTransaction.category)
    await message.answer("Category အသစ်ထည့်ပါ။", reply_markup=flow_keyboard())


@router.message(EditTransaction.category)
async def edit_category_step(message: Message, state: FSMContext):
    category = (message.text or "").strip()
    if not category or len(category) > 64:
        await message.answer("Category အမည်ကို 1 မှ 64 လုံးအတွင်း ထည့်ပါ။")
        return
    await state.update_data(category=category)
    await state.set_state(EditTransaction.note)
    await message.answer("မှတ်ချက်အသစ်ထည့်ပါ။ မလိုပါက - ဟု ရိုက်ပါ။", reply_markup=flow_keyboard())


@router.message(EditTransaction.note)
async def edit_note_step(message: Message, session, state: FSMContext):
    note = (message.text or "").strip()
    if note == "-":
        note = ""
    if len(note) > 500:
        await message.answer("မှတ်ချက်သည် စာလုံး 500 ထက် မကျော်ရပါ။")
        return
    data = await state.get_data()
    ok = await update_transaction(
        session, uid(message), data["transaction_id"], parse_amount(data["amount"]),
        data["currency"], data["category"], note,
    )
    await state.clear()
    await message.answer("✅ စာရင်းအချက်အလက်အားလုံး ပြင်ဆင်ပြီးပါပြီ။" if ok else "မှတ်တမ်းကို မတွေ့ပါ။")


@router.message(Command("delete"))
async def delete_cmd(message: Message, session):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("အသုံးပြုပုံ: /delete ID")
        return
    item = await get_transaction(session, uid(message), int(parts[1]))
    if item is None:
        await message.answer("ဒီ ID ကို သင့်စာရင်းထဲမှာ မတွေ့ပါ။")
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="ဖျက်မယ်", callback_data=f"delete:{item.id}"),
        InlineKeyboardButton(text="မဖျက်တော့ပါ", callback_data="delete:cancel"),
    ]])
    await message.answer(
        f"#{item.id} | {item.amount:,.2f} {item.currency} | {item.category}\nဒီစာရင်းကို ဖျက်မှာ သေချာပါသလား။",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("delete:"))
async def delete_confirm(callback: CallbackQuery, session):
    if not callback.message or callback.message.chat.type != "private":
        await callback.answer()
        return
    action = callback.data.split(":", 1)[1]
    if action == "cancel":
        await callback.message.edit_text("ဖျက်ခြင်းကို ပယ်ဖျက်လိုက်ပါပြီ။")
        await callback.answer()
        return
    if not action.isdigit():
        await callback.answer("မမှန်ကန်သော Request", show_alert=True)
        return
    ok = await delete_transaction(session, callback.from_user.id, int(action))
    await callback.message.edit_text("🗑 စာရင်းဖျက်ပြီးပါပြီ။" if ok else "ဒီစာရင်းကို ဖျက်ခွင့်မရှိပါ သို့မဟုတ် မတွေ့ပါ။")
    await callback.answer()


@router.message(Command("export"))
@router.message(F.text == "📊 Excel ထုတ်ရန်")
async def export(message: Message, session, settings):
    items = await get_user_transactions(session, uid(message), 10000)
    if not items:
        await message.answer("Export လုပ်ရန် မှတ်တမ်းမရှိသေးပါ။")
        return
    data = excel_file(items, settings.timezone)
    await message.answer_document(
        BufferedInputFile(data.read(), filename="my_expenses.xlsx"),
        caption=f"သင့်ကိုယ်ပိုင်စာရင်း Excel ဖိုင် ({len(items)} records)",
    )


@router.callback_query(F.data.in_({"tx:confirm", "tx:cancel"}))
async def transaction_confirmation(callback: CallbackQuery, session, state: FSMContext, settings):
    if not callback.message or callback.message.chat.type != "private":
        await callback.answer()
        return
    if await state.get_state() != ConfirmTransaction.confirm.state:
        await callback.answer("ဒီအတည်ပြုမှု သက်တမ်းကုန်သွားပါပြီ။", show_alert=True)
        return
    if callback.data == "tx:cancel":
        await state.clear()
        await callback.message.edit_text("စာရင်းသိမ်းဆည်းခြင်းကို ပယ်ဖျက်လိုက်ပါပြီ။")
        await callback.answer()
        await callback.message.answer("ပင်မ Menu ကို ပြန်ရောက်ပါပြီ။", reply_markup=main_menu())
        return
    data = await state.get_data()
    try:
        item = await add_transaction(
            session, callback.from_user.id, data["kind"], parse_amount(data["amount"]),
            data["currency"], data["category"], data.get("note", ""), data.get("wallet_id"),
        )
    except (ValueError, KeyError):
        await state.clear()
        await callback.message.edit_text("စာရင်းသိမ်းရာတွင် ပြဿနာရှိနေပါတယ်။ ပြန်စမ်းကြည့်ပါ။")
        await callback.answer()
        return
    await state.clear()
    label = "အသုံးစရိတ်" if item.kind == "expense" else "ဝင်ငွေ"
    await callback.message.edit_text(
        f"✅ စာရင်းသွင်းပြီးပါပြီ\nအမျိုးအစား: {label}\n"
        f"ပမာဏ: {item.amount:,.2f} {item.currency}\n"
        f"Category: {item.category}\nID: {item.id}"
    )
    await callback.answer("သိမ်းဆည်းပြီးပါပြီ")
    if item.kind == "expense":
        now = datetime.now(settings.timezone)
        alerts = []
        for period in ("daily", "monthly"):
            if period == "daily":
                start = datetime.combine(now.date(), time.min, tzinfo=settings.timezone)
                end = start + timedelta(days=1)
            else:
                start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
            progress = await budget_progress(
                session, callback.from_user.id, item.currency, period, start, end
            )
            if progress:
                limit_amount, spent = progress
                percent = spent / limit_amount * 100
                label = "နေ့စဉ်" if period == "daily" else "လစဉ်"
                if percent >= 100:
                    alerts.append(f"🚨 {label} Budget ကျော်လွန်နေပါပြီ ({percent:.0f}%)")
                elif percent >= 80:
                    alerts.append(f"⚠️ {label} Budget {percent:.0f}% အသုံးပြုပြီးပါပြီ")
        if alerts:
            await callback.message.answer("\n".join(alerts))
    await callback.message.answer("နောက်ထပ် လုပ်ဆောင်ချက် ရွေးပါ။", reply_markup=main_menu())


