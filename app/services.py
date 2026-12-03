from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from sqlalchemy import select, func
from app.db import User, Category, Transaction

DEFAULT_CATEGORIES = {
    "expense": ["စားသောက်စရိတ်", "သွားလာစရိတ်", "Shopping", "အိမ်အသုံးစရိတ်", "ကျန်းမာရေး", "အခြား"],
    "income": ["လစာ", "လုပ်ငန်းဝင်ငွေ", "အခြားဝင်ငွေ"],
}

async def register_user(session, telegram_id: int, first_name: str):
    user = await session.get(User, telegram_id)
    if user is None:
        user = User(id=telegram_id, first_name=first_name[:128])
        session.add(user)
        for kind, names in DEFAULT_CATEGORIES.items():
            session.add_all([Category(user_id=telegram_id, name=n, kind=kind) for n in names])
        await session.commit()
    elif user.first_name != first_name[:128]:
        user.first_name = first_name[:128]
        await session.commit()

def parse_amount(raw: str) -> Decimal:
    try:
        amount = Decimal(raw.replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValueError("ငွေပမာဏ မှန်ကန်စွာ ထည့်ပါ။") from exc
    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999.99"):
        raise ValueError("ငွေပမာဏသည် သုညထက်ကြီးပြီး သတ်မှတ်ကန့်သတ်ချက်အတွင်း ဖြစ်ရပါမယ်။")
    return amount.quantize(Decimal("0.01"))

async def add_transaction(session, user_id: int, kind: str, amount: Decimal, currency: str, category: str, note: str):
    if kind not in ("expense", "income") or currency not in ("MMK", "THB"):
        raise ValueError("Invalid transaction type or currency")
    category_name = category.strip()[:64]
    existing_category = await session.scalar(
        select(Category).where(
            Category.user_id == user_id,
            Category.kind == kind,
            Category.name == category_name,
        )
    )
    if existing_category is None:
        session.add(Category(user_id=user_id, name=category_name, kind=kind))

    item = Transaction(user_id=user_id, kind=kind, amount=amount, currency=currency,
                       category=category_name, note=note[:500])
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item

async def get_user_transactions(session, user_id: int, limit: int = 30):
    result = await session.scalars(
        select(Transaction).where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(limit)
    )
    return list(result)

async def update_amount(session, user_id: int, transaction_id: int, amount: Decimal):
    item = await session.scalar(select(Transaction).where(
        Transaction.id == transaction_id, Transaction.user_id == user_id
    ))
    if item is None:
        return False
    item.amount = amount
    await session.commit()
    return True

async def delete_transaction(session, user_id: int, transaction_id: int):
    item = await session.scalar(select(Transaction).where(
        Transaction.id == transaction_id, Transaction.user_id == user_id
    ))
    if item is None:
        return False
    await session.delete(item)
    await session.commit()
    return True

async def summary(session, user_id: int, start: datetime, end: datetime):
    rows = await session.execute(
        select(Transaction.kind, Transaction.currency, func.sum(Transaction.amount))
        .where(Transaction.user_id == user_id, Transaction.created_at >= start,
               Transaction.created_at < end)
        .group_by(Transaction.kind, Transaction.currency)
    )
    return list(rows)

def excel_file(items):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(["ID", "Date (UTC)", "Type", "Amount", "Currency", "Category", "Note"])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="34495E")
    for item in items:
        ws.append([item.id, item.created_at.isoformat() if item.created_at else "",
                   item.kind, float(item.amount), item.currency, item.category, item.note])
    ws.freeze_panes = "A2"
    for col, width in {"A":10,"B":28,"C":12,"D":16,"E":12,"F":22,"G":40}.items():
        ws.column_dimensions[col].width = width
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output
