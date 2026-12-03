from datetime import datetime, time, timedelta
from aiogram import F, Router
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, BufferedInputFile
from sqlalchemy import select
from app.db import Category
from app.keyboards import main_menu
from app.states import AddTransaction, EditTransaction
from app.services import (add_transaction, delete_transaction, excel_file, get_user_transactions,
                          parse_amount, register_user, summary, update_amount)

class EnsureRegisteredMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Message, data: dict):
        if event.chat.type == "private" and event.from_user:
            await register_user(data["session"], event.from_user.id, event.from_user.first_name or "")
        return await handler(event, data)


router = Router()
# Enforce private-chat-only behavior and register every private-chat user automatically.
router.message.filter(F.chat.type == "private")
router.message.middleware(EnsureRegisteredMiddleware())

def uid(message: Message) -> int:
    return message.from_user.id

async def ensure_user(message: Message, session):
    await register_user(session, uid(message), message.from_user.first_name or "")

@router.message(CommandStart())
async def start(message: Message, session):
    if message.chat.type != "private":
        return
    await ensure_user(message, session)
    await message.answer(
        "မင်္ဂလာပါ 👋\nသင့်ရဲ့ ကိုယ်ပိုင် ဝင်ငွေ/အသုံးစရိတ်စာရင်းကို ဒီ Bot မှာ သီးသန့်မှတ်တမ်းတင်နိုင်ပါတယ်။\n\n"
        "➕ အသုံးစရိတ် သို့မဟုတ် 💰 ဝင်ငွေ ကိုနှိပ်ပြီး စတင်ပါ။",
        reply_markup=main_menu(),
    )

@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("လုပ်ဆောင်မှုကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=main_menu())

async def begin_add(message: Message, state: FSMContext, kind: str):
    await state.clear()
    await state.update_data(kind=kind)
    await state.set_state(AddTransaction.amount)
    await message.answer("ငွေပမာဏ ထည့်ပါ။ ဥပမာ - 5000")

@router.message(F.text.in_({"➕ အသုံးစရိတ်", "/add"}))
async def begin_expense(message: Message, state: FSMContext):
    if message.chat.type == "private":
        await begin_add(message, state, "expense")

@router.message(F.text == "💰 ဝင်ငွေ")
async def begin_income(message: Message, state: FSMContext):
    if message.chat.type == "private":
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
    await message.answer("ငွေကြေးရွေးပါ။\n/MMK - မြန်မာကျပ်\n/THB - ထိုင်းဘတ်")

@router.message(AddTransaction.currency)
async def currency_step(message: Message, state: FSMContext):
    currency = (message.text or "").strip().upper().replace("/", "")
    if currency not in ("MMK", "THB"):
        await message.answer("MMK သို့မဟုတ် THB ကို ရွေးပါ။")
        return
    await state.update_data(currency=currency)
    data = await state.get_data()
    await state.set_state(AddTransaction.category)
    await message.answer("အမျိုးအစားအမည် ရိုက်ထည့်ပါ။ /categories ဖြင့် ကြည့်နိုင်ပါတယ်။")

@router.message(AddTransaction.category)
async def category_step(message: Message, state: FSMContext, session):
    category = (message.text or "").strip()
    if not category or len(category) > 64:
        await message.answer("အမျိုးအစားအမည် 1-64 လုံး ထည့်ပါ။")
        return
    data = await state.get_data()
    await state.update_data(category=category)
    await state.set_state(AddTransaction.note)
    await message.answer("မှတ်ချက် ထည့်ပါ။ မလိုပါက - ဟု ရိုက်ပါ။")

@router.message(AddTransaction.note)
async def note_step(message: Message, state: FSMContext, session):
    data = await state.get_data()
    note = (message.text or "").strip()
    if note == "-":
        note = ""
    try:
        item = await add_transaction(session, uid(message), data["kind"],
                    parse_amount(data["amount"]), data["currency"], data["category"], note)
    except (ValueError, KeyError):
        await state.clear()
        await message.answer("စာရင်းသွင်းရာတွင် ပြဿနာရှိနေပါတယ်။ ပြန်စမ်းကြည့်ပါ။")
        return
    await state.clear()
    label = "အသုံးစရိတ်" if item.kind == "expense" else "ဝင်ငွေ"
    await message.answer(
        f"✅ စာရင်းသွင်းပြီးပါပြီ\nအမျိုးအစား: {label}\nပမာဏ: {item.amount:,.2f} {item.currency}\n"
        f"Category: {item.category}\nID: {item.id}", reply_markup=main_menu()
    )

@router.message(Command("categories"))
async def categories(message: Message, session):
    await ensure_user(message, session)
    rows = await session.scalars(select(Category).where(Category.user_id == uid(message)).order_by(Category.kind, Category.id))
    await message.answer("\n".join(f"{r.kind}: {r.name}" for r in rows) or "အမျိုးအစား မရှိသေးပါ။")

async def send_summary(message: Message, session, start: datetime, end: datetime, title: str):
    rows = await summary(session, uid(message), start, end)
    lines = [title]
    if not rows:
        lines.append("စာရင်းမရှိသေးပါ။")
    for kind, currency, amount in rows:
        label = "အသုံးစရိတ်" if kind == "expense" else "ဝင်ငွေ"
        lines.append(f"{label}: {amount or 0:,.2f} {currency}")
    await message.answer("\n".join(lines), reply_markup=main_menu())

@router.message(Command("today"))
@router.message(F.text == "📅 ဒီနေ့စာရင်း")
async def today(message: Message, session, settings):
    now = datetime.now(settings.timezone)
    start = datetime.combine(now.date(), time.min, tzinfo=settings.timezone)
    end = start + timedelta(days=1)
    await send_summary(message, session, start, end, "📅 ဒီနေ့စာရင်း")

@router.message(Command("month"))
@router.message(F.text == "🗓 လစဉ်စာရင်း")
async def month(message: Message, session, settings):
    now = datetime.now(settings.timezone)
    local_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if now.month == 12:
        next_month = local_start.replace(year=now.year + 1, month=1)
    else:
        next_month = local_start.replace(month=now.month + 1)
    await send_summary(message, session, local_start, next_month, f"🗓 {now:%Y-%m} လစဉ်စာရင်း")

@router.message(Command("history"))
@router.message(F.text == "📋 မှတ်တမ်း")
async def history(message: Message, session):
    items = await get_user_transactions(session, uid(message), 20)
    if not items:
        await message.answer("မှတ်တမ်း မရှိသေးပါ။")
        return
    lines = ["📋 နောက်ဆုံးမှတ်တမ်းများ"]
    for x in items:
        lines.append(f"#{x.id} | {x.kind} | {x.amount:,.2f} {x.currency} | {x.category}")
    lines.append("\nပြင်ရန်: /edit ID\nဖျက်ရန်: /delete ID")
    await message.answer("\n".join(lines))

@router.message(Command("edit"))
async def edit_start(message: Message, session, state: FSMContext):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("အသုံးပြုပုံ: /edit ID")
        return
    item = await session.scalar(select(__import__("app.db", fromlist=["Transaction"]).Transaction).where(
        __import__("app.db", fromlist=["Transaction"]).Transaction.id == int(parts[1]),
        __import__("app.db", fromlist=["Transaction"]).Transaction.user_id == uid(message)))
    if item is None:
        await message.answer("ဒီ ID ကို သင့်စာရင်းထဲမှာ မတွေ့ပါ။")
        return
    await state.clear()
    await state.update_data(transaction_id=item.id)
    await state.set_state(EditTransaction.amount)
    await message.answer(f"#{item.id} အတွက် ပမာဏအသစ် ထည့်ပါ။")

@router.message(EditTransaction.amount)
async def edit_amount_step(message: Message, session, state: FSMContext):
    try:
        amount = parse_amount(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return
    data = await state.get_data()
    ok = await update_amount(session, uid(message), data["transaction_id"], amount)
    await state.clear()
    await message.answer("✅ ပြင်ဆင်ပြီးပါပြီ။" if ok else "မှတ်တမ်းကို မတွေ့ပါ။")

@router.message(Command("delete"))
async def delete_cmd(message: Message, session):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("အသုံးပြုပုံ: /delete ID")
        return
    ok = await delete_transaction(session, uid(message), int(parts[1]))
    await message.answer("🗑 ဖျက်ပြီးပါပြီ။" if ok else "မှတ်တမ်းကို မတွေ့ပါ။")

@router.message(Command("export"))
@router.message(F.text == "📊 Excel ထုတ်ရန်")
async def export(message: Message, session):
    items = await get_user_transactions(session, uid(message), 10000)
    if not items:
        await message.answer("Export လုပ်ရန် မှတ်တမ်းမရှိသေးပါ။")
        return
    data = excel_file(items)
    await message.answer_document(BufferedInputFile(data.read(), filename="my_expenses.xlsx"),
                                  caption="သင့်ကိုယ်ပိုင်စာရင်း Excel ဖိုင်")
