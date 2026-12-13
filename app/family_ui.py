from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select

from app.db import User
from app.family_db import FamilyMember
from app.family_service import (
    add_family_transaction,
    create_family,
    create_invite,
    get_family_context,
    get_family_transactions,
    join_family,
    leave_family,
    list_family_members,
    remove_family_member,
)
from app.plans import effective_plan
from app.extended_db import Entitlement
from app.services import parse_amount, register_user

router = Router()
router.message.filter(F.chat.type == "private")


class FamilyFlow(StatesGroup):
    create_name = State()
    join_code = State()
    transaction_amount = State()
    transaction_currency = State()
    transaction_category = State()
    transaction_note = State()\n    budget_currency = State()\n    budget_period = State()\n    budget_amount = State()


def _uid(event):
    return event.from_user.id


def _inline(rows):
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
        for row in rows
    ])


def _family_currency():
    return _inline([
        [("MMK", "family:currency:MMK"), ("THB", "family:currency:THB")],
        [("Cancel", "family:cancel")],
    ])


async def _show_family(message, session, user_id):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None:
        entitlement = await session.get(Entitlement, user_id)
        plan = effective_plan(entitlement).upper()
        rows = [[("🔑 Invite Code ဖြင့် Join", "family:join")]]
        if plan == "FAMILY":
            rows.insert(0, [("➕ Family Workspace ဖန်တီး", "family:create")])
        rows.append([("💎 Plans & Membership", "family:plans")])
        await message.answer(
            "👨‍👩‍👧‍👦 Family Space\\n"
            f"လက်ရှိ Plan: {plan}\\n"
            "Family Workspace တစ်ခုဖန်တီးရန် Family Plan လိုအပ်ပါသည်။ "
            "အခြားသူ၏ Invite Code ဖြင့် Join လုပ်ရန် Free Plan ဖြင့်လည်း ရပါသည်။",
            reply_markup=_inline(rows),
        )
        return

    members = await list_family_members(session, family.id)
    if not entitled:
        locked_buttons = [[("💎 Plans & Membership", "family:plans")]]
        if member.role != "owner":
            locked_buttons.append([("🚪 Leave Workspace", "family:leave")])
        await message.answer(
            f"🔒 {family.name} — Family Workspace ကို ယာယီ Lock လုပ်ထားပါသည်။\\n"
            "Owner ၏ Family Plan သက်တမ်းကုန်ဆုံးနေသောကြောင့် Shared Data ကို ဖွင့်မရသေးပါ။",
            reply_markup=_inline(locked_buttons),
        )
        return

    lines = [
        f"👨‍👩‍👧‍👦 {family.name}",
        f"Members: {len(members)}/6",
        f"Role: {member.role.upper()}",
        "",
    ]
    for item in members:
        user = await session.get(User, item.user_id)
        display = user.first_name if user and user.first_name else str(item.user_id)
        lines.append(f"• {display} — {item.role}")
    buttons = [
        [("➕ Shared Transaction", "family:add"), ("📊 Recent Activity", "family:activity")],
        [("💰 Shared Budget", "family:budget"), ("⚙️ Set Budget", "family:budgetset")],
    ]
    if member.role == "owner":
        buttons += [
            [("🔑 Create Invite Code", "family:invite")],
            [("👥 Manage Members", "family:members")],
        ]
    else:
        buttons += [[("🚪 Leave Workspace", "family:leave")]]
    await message.answer("\\n".join(lines), reply_markup=_inline(buttons))


@router.message(F.text == "👨‍👩‍👧‍👦 Family Space")
async def family_home_message(m: Message, session):
    await _show_family(m, session, _uid(m))


@router.callback_query(F.data == "family:home")
async def family_home_callback(c: CallbackQuery, session, state: FSMContext):
    await state.clear()
    await _show_family(c.message, session, _uid(c))
    await c.answer()


@router.callback_query(F.data == "family:plans")
async def family_plans(c: CallbackQuery):
    await c.message.answer(
        "👨‍👩‍👧‍👦 Family Plan ကို Plans & Membership မှ ရွေးချယ်ဝယ်ယူနိုင်ပါပြီ။",
        reply_markup=_inline([[("Family Plan ကိုကြည့်ရန်", "plan:family")], [("⬅️ Family Space", "family:home")]]),
    )
    await c.answer()


@router.callback_query(F.data == "family:create")
async def family_create_start(c: CallbackQuery, state: FSMContext, session):
    entitlement = await session.get(Entitlement, _uid(c))
    if effective_plan(entitlement) != "family":
        await c.answer("Family Plan လိုအပ်ပါသည်။", show_alert=True)
        return
    await state.clear()
    await state.set_state(FamilyFlow.create_name)
    await c.message.answer("Family Workspace အမည် ထည့်ပါ။ (2–64 လုံး)")
    await c.answer()


@router.message(FamilyFlow.create_name)
async def family_create_name(m: Message, state: FSMContext, session):
    try:
        await register_user(session, _uid(m), m.from_user.first_name or "User")
        family = await create_family(session, _uid(m), m.text or "")
    except (ValueError, PermissionError) as exc:
        await m.answer(str(exc))
        return
    await state.clear()
    await m.answer(f"✅ Family Workspace “{family.name}” ဖန်တီးပြီးပါပြီ။", reply_markup=_inline([[("Open Family Space", "family:home")]]))


@router.callback_query(F.data == "family:invite")
async def family_invite(c: CallbackQuery, session):
    try:
        code, expires = await create_invite(session, _uid(c))
    except (ValueError, PermissionError) as exc:
        await c.answer(str(exc), show_alert=True)
        return
    await c.message.answer(
        f"🔑 Family Invite Code: <code>{code}</code>\\n"
        f"သက်တမ်းကုန်ဆုံးချိန်: {expires:%Y-%m-%d %H:%M} UTC\\n"
        "ဒီ Code ကို ယုံကြည်ရသူတွေနဲ့သာ မျှဝေပါ။ တစ်ကြိမ်သာ အသုံးပြုနိုင်ပြီး 24 နာရီအတွင်း သက်တမ်းကုန်ပါမည်။",
        parse_mode="HTML",
        reply_markup=_inline([[("⬅️ Family Space", "family:home")]]),
    )
    await c.answer()


@router.callback_query(F.data == "family:join")
async def family_join_start(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(FamilyFlow.join_code)
    await c.message.answer("Family Owner ပေးထားသော 12 လုံး Invite Code ထည့်ပါ။")
    await c.answer()


@router.message(FamilyFlow.join_code)
async def family_join_code(m: Message, state: FSMContext, session):
    try:
        await register_user(session, _uid(m), m.from_user.first_name or "User")
        family, member = await join_family(session, _uid(m), m.text or "")
    except (ValueError, PermissionError) as exc:
        await m.answer(str(exc))
        return
    await state.clear()
    await m.answer(
        f"✅ {family.name} Family Workspace ထဲသို့ ဝင်ရောက်ပြီးပါပြီ။",
        reply_markup=_inline([[("Open Family Space", "family:home")]]),
    )


@router.callback_query(F.data == "family:add")
async def family_add_start(c: CallbackQuery, state: FSMContext, session):
    family, member, entitled = await get_family_context(session, _uid(c))
    if family is None or not entitled:
        await c.answer("Active Family Workspace မရှိပါ။", show_alert=True)
        return
    await state.clear()
    await c.message.answer(
        "Shared Transaction အမျိုးအစားရွေးပါ။",
        reply_markup=_inline([
            [("➖ Expense", "family:kind:expense"), ("➕ Income", "family:kind:income")],
            [("Cancel", "family:cancel")],
        ]),
    )
    await c.answer()


@router.callback_query(F.data.startswith("family:kind:"))
async def family_kind(c: CallbackQuery, state: FSMContext, session):
    family, member, entitled = await get_family_context(session, _uid(c))
    kind = c.data.rsplit(":", 1)[1]
    if family is None or not entitled or kind not in {"expense", "income"}:
        await c.answer("ရွေးချယ်မှု မမှန်ကန်ပါ။", show_alert=True)
        return
    await state.clear()
    await state.update_data(kind=kind)
    await state.set_state(FamilyFlow.transaction_amount)
    await c.message.answer("ငွေပမာဏ ထည့်ပါ။")
    await c.answer()


@router.message(FamilyFlow.transaction_amount)
async def family_transaction_amount(m: Message, state: FSMContext):
    try:
        amount = parse_amount(m.text or "")
    except ValueError as exc:
        await m.answer(str(exc))
        return
    await state.update_data(amount=str(amount))
    await state.set_state(FamilyFlow.transaction_currency)
    await m.answer("Currency ရွေးပါ။", reply_markup=_family_currency())


@router.callback_query(F.data.startswith("family:currency:"))
async def family_transaction_currency(c: CallbackQuery, state: FSMContext):
    currency = c.data.rsplit(":", 1)[1]
    if currency not in {"MMK", "THB"}:
        await c.answer("Currency မမှန်ပါ။", show_alert=True)
        return
    await state.update_data(currency=currency)
    await state.set_state(FamilyFlow.transaction_category)
    await c.message.answer("Category အမည်ထည့်ပါ။")
    await c.answer()


@router.message(FamilyFlow.transaction_category)
async def family_transaction_category(m: Message, state: FSMContext):
    category = (m.text or "").strip()[:64]
    if not category:
        await m.answer("Category ထည့်ပါ။")
        return
    await state.update_data(category=category)
    await state.set_state(FamilyFlow.transaction_note)
    await m.answer("မှတ်ချက် ထည့်ပါ။ မထည့်လိုပါက - ဟု ရိုက်ပါ။")


@router.message(FamilyFlow.transaction_note)
async def family_transaction_note(m: Message, state: FSMContext, session):
    data = await state.get_data()
    note = "" if (m.text or "").strip() == "-" else (m.text or "").strip()
    try:
        row = await add_family_transaction(
            session, _uid(m), data["kind"], Decimal(data["amount"]),
            data["currency"], data["category"], note,
        )
    except (ValueError, PermissionError) as exc:
        await m.answer(str(exc))
        return
    await state.clear()
    await m.answer(
        f"✅ Shared Transaction #{row.id} သိမ်းပြီးပါပြီ။\\n"
        f"{row.kind.upper()} · {row.amount:,.2f} {row.currency} · {row.category}",
        reply_markup=_inline([[("Open Family Space", "family:home")]]),
    )


@router.callback_query(F.data == "family:activity")
async def family_activity(c: CallbackQuery, session):
    try:
        family, rows = await get_family_transactions(session, _uid(c), limit=15)
    except PermissionError as exc:
        await c.answer(str(exc), show_alert=True)
        return
    if not rows:
        body = f"{family.name} — Shared Transaction မရှိသေးပါ။"
    else:
        lines = [f"📊 {family.name} — Recent Activity"]
        for row in rows:
            user = await session.get(User, row.created_by_user_id)
            name = user.first_name if user and user.first_name else str(row.created_by_user_id)
            sign = "−" if row.kind == "expense" else "+"
            lines.append(f"{sign}{row.amount:,.2f} {row.currency} · {row.category} · {name}")
        body = "\\n".join(lines)
    await c.message.answer(body, reply_markup=_inline([[("⬅️ Family Space", "family:home")]]))
    await c.answer()


@router.callback_query(F.data == "family:budget")
async def family_budget_view(c: CallbackQuery, session, settings):
    try:
        family, budgets = await get_family_budgets(session, _uid(c))
    except PermissionError as exc:
        await c.answer(str(exc), show_alert=True)
        return
    if not budgets:
        body = f"{family.name} — Shared Budget မသတ်မှတ်ရသေးပါ။"
    else:
        lines = [f"💰 {family.name} — Shared Budgets"]
        for budget in budgets:
            spent = await get_family_budget_spend(
                session, _uid(c), budget.currency, budget.period, settings.timezone
            )
            percent = min(100, float(spent / budget.limit_amount * 100))
            lines.append(
                f"• {budget.period.upper()} {budget.currency}: "
                f"{spent:,.2f} / {budget.limit_amount:,.2f} ({percent:.1f}%)"
            )
        body = "\\n".join(lines)
    await c.message.answer(
        body,
        reply_markup=_inline([[("⚙️ Set / Update Budget", "family:budgetset")], [("⬅️ Family Space", "family:home")]]),
    )
    await c.answer()


@router.callback_query(F.data == "family:budgetset")
async def family_budget_set_start(c: CallbackQuery, state: FSMContext, session):
    family, member, entitled = await get_family_context(session, _uid(c))
    if family is None or not entitled:
        await c.answer("Active Family Workspace မရှိပါ။", show_alert=True)
        return
    await state.clear()
    await state.set_state(FamilyFlow.budget_currency)
    await c.message.answer("Shared Budget Currency ရွေးပါ။", reply_markup=_family_currency())
    await c.answer()


@router.callback_query(F.data.startswith("family:currency:"))
async def family_transaction_currency(c: CallbackQuery, state: FSMContext):
    currency = c.data.rsplit(":", 1)[1]
    if currency not in {"MMK", "THB"}:
        await c.answer("Currency မမှန်ပါ။", show_alert=True)
        return
    current_state = await state.get_state()
    if current_state == FamilyFlow.budget_currency.state:
        await state.update_data(budget_currency=currency)
        await state.set_state(FamilyFlow.budget_period)
        await c.message.answer(
            "Budget Period ရွေးပါ။",
            reply_markup=_inline([
                [("Daily", "family:budgetperiod:daily"), ("Monthly", "family:budgetperiod:monthly")],
                [("Cancel", "family:cancel")],
            ]),
        )
        await c.answer()
        return
    await state.update_data(currency=currency)
    await state.set_state(FamilyFlow.transaction_category)
    await c.message.answer("Category အမည်ထည့်ပါ။")
    await c.answer()


@router.callback_query(F.data.startswith("family:budgetperiod:"))
async def family_budget_period(c: CallbackQuery, state: FSMContext):
    period = c.data.rsplit(":", 1)[1]
    if period not in {"daily", "monthly"}:
        await c.answer("Budget Period မမှန်ပါ။", show_alert=True)
        return
    await state.update_data(budget_period=period)
    await state.set_state(FamilyFlow.budget_amount)
    await c.message.answer("Shared Budget Limit ပမာဏ ထည့်ပါ။")
    await c.answer()


@router.message(FamilyFlow.budget_amount)
async def family_budget_amount(m: Message, state: FSMContext, session):
    try:
        amount = parse_amount(m.text or "")
    except ValueError as exc:
        await m.answer(str(exc))
        return
    data = await state.get_data()
    try:
        row = await set_family_budget(
            session, _uid(m), data["budget_currency"], data["budget_period"], amount
        )
    except (ValueError, PermissionError) as exc:
        await m.answer(str(exc))
        return
    await state.clear()
    await m.answer(
        f"✅ {row.period.upper()} Family Budget: {row.limit_amount:,.2f} {row.currency}",
        reply_markup=_inline([[("View Shared Budget", "family:budget")], [("Family Space", "family:home")]]),
    )


@router.callback_query(F.data == "family:members")
async def family_members(c: CallbackQuery, session):
    family, member, entitled = await get_family_context(session, _uid(c))
    if family is None or not entitled or member.role != "owner":
        await c.answer("Owner သာ Member စီမံနိုင်ပါသည်။", show_alert=True)
        return
    members = await list_family_members(session, family.id)
    lines = ["👥 Family Members"]
    buttons = []
    for item in members:
        user = await session.get(User, item.user_id)
        name = user.first_name if user and user.first_name else str(item.user_id)
        lines.append(f"• {name} ({item.role})")
        if item.user_id != _uid(c):
            buttons.append([(f"Remove {name}", f"family:remove:{item.user_id}")])
    buttons.append([("⬅️ Family Space", "family:home")])
    await c.message.answer("\\n".join(lines), reply_markup=_inline(buttons))
    await c.answer()


@router.callback_query(F.data.startswith("family:remove:"))
async def family_remove_start(c: CallbackQuery, session):
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("User ID မမှန်ပါ။", show_alert=True)
        return
    family, member, entitled = await get_family_context(session, _uid(c))
    if family is None or not entitled or member.role != "owner":
        await c.answer("Owner သာ Member ဖယ်ရှားနိုင်ပါသည်။", show_alert=True)
        return
    await c.message.answer(
        f"User {raw} ကို Family မှ ဖယ်ရှားရန် အတည်ပြုပါ။",
        reply_markup=_inline([
            [("အတည်ပြု ဖယ်ရှားရန်", f"family:removeconfirm:{raw}")],
            [("Cancel", "family:members")],
        ]),
    )
    await c.answer()


@router.callback_query(F.data.startswith("family:removeconfirm:"))
async def family_remove_confirm(c: CallbackQuery, session):
    raw = c.data.rsplit(":", 1)[1]
    if not raw.isdigit():
        await c.answer("User ID မမှန်ပါ။", show_alert=True)
        return
    try:
        await remove_family_member(session, _uid(c), int(raw))
    except (ValueError, PermissionError) as exc:
        await c.answer(str(exc), show_alert=True)
        return
    await c.message.answer(f"✅ User {raw} ကို Family မှ ဖယ်ရှားပြီးပါပြီ။")
    await c.answer()


@router.callback_query(F.data == "family:leave")
async def family_leave_start(c: CallbackQuery, session):
    family, member, entitled = await get_family_context(session, _uid(c))
    if family is None:
        await c.answer("Family Workspace မရှိပါ။", show_alert=True)
        return
    if member.role == "owner":
        await c.answer("Owner သည် Workspace မှ တိုက်ရိုက်ထွက်၍မရပါ။", show_alert=True)
        return
    await c.message.answer(
        f"{family.name} မှ ထွက်ရန် အတည်ပြုပါ။",
        reply_markup=_inline([
            [("ထွက်မည်", "family:leaveconfirm")],
            [("Cancel", "family:home")],
        ]),
    )
    await c.answer()


@router.callback_query(F.data == "family:leaveconfirm")
async def family_leave_confirm(c: CallbackQuery, session):
    try:
        family = await leave_family(session, _uid(c))
    except (ValueError, PermissionError) as exc:
        await c.answer(str(exc), show_alert=True)
        return
    await c.message.answer(f"✅ {family.name} မှ ထွက်ပြီးပါပြီ။")
    await c.answer()


@router.callback_query(F.data == "family:cancel")
async def family_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("လုပ်ဆောင်မှု ပယ်ဖျက်ပြီးပါပြီ။", reply_markup=_inline([[("Family Space", "family:home")]]))
    await c.answer()
