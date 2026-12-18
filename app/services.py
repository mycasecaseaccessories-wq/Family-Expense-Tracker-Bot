from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO
from sqlalchemy import select, func, or_
from app.db import User, Category, Transaction, Budget, SavingsGoal
from app.extended_db import Wallet, WalletTransfer

DEFAULT_CATEGORIES = {
    "expense": ["စားသောက်စရိတ်", "သွားလာစရိတ်", "Shopping", "အိမ်အသုံးစရိတ်", "ကျန်းမာရေး", "အခြား"],
    "income": ["လစာ", "လုပ်ငန်းဝင်ငွေ", "အခြားဝင်ငွေ"],
}


async def register_user(session, telegram_id: int, first_name: str):
    user = await session.get(User, telegram_id)
    if user is None:
        user = User(id=telegram_id, first_name=first_name[:128])
        session.add(user)
        # Persist the parent user row before inserting categories that reference it.
        await session.flush()
        for kind, names in DEFAULT_CATEGORIES.items():
            session.add_all([Category(user_id=telegram_id, name=name, kind=kind) for name in names])
        await session.commit()
    elif user.first_name != first_name[:128]:
        user.first_name = first_name[:128]
        await session.commit()


def parse_amount(raw: str) -> Decimal:
    try:
        amount = Decimal(raw.replace(",", "").strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError("ငွေပမာဏ မှန်ကန်စွာ ထည့်ပါ။") from exc
    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999.99"):
        raise ValueError("ငွေပမာဏသည် သုညထက်ကြီးပြီး သတ်မှတ်ကန့်သတ်ချက်အတွင်း ဖြစ်ရပါမယ်။")
    return amount.quantize(Decimal("0.01"))


async def add_transaction(session, user_id: int, kind: str, amount: Decimal, currency: str, category: str, note: str, wallet_id: int | None = None):
    category_name = category.strip()[:64]
    note_text = note.strip()[:500]
    if kind not in ("expense", "income") or currency not in ("MMK", "THB"):
        raise ValueError("Invalid transaction type or currency")
    if not category_name:
        raise ValueError("Category is required")
    existing_category = await session.scalar(
        select(Category).where(
            Category.user_id == user_id, Category.kind == kind, Category.name == category_name
        )
    )
    if existing_category is None:
        session.add(Category(user_id=user_id, name=category_name, kind=kind))
    if wallet_id is not None:
        wallet = await session.scalar(
            select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
        )
        if wallet is None or wallet.currency != currency:
            raise ValueError("ရွေးထားသော Wallet မမှန်ကန်ပါ သို့မဟုတ် Currency မတူပါ။")
    item = Transaction(
        user_id=user_id, kind=kind, amount=amount, currency=currency,
        category=category_name, note=note_text, wallet_id=wallet_id,
    )
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item


async def get_transaction(session, user_id: int, transaction_id: int):
    return await session.scalar(
        select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == user_id)
    )


async def get_user_transactions(session, user_id: int, limit: int = 30):
    result = await session.scalars(
        select(Transaction).where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(limit)
    )
    return list(result)


async def get_user_transactions_page(session, user_id: int, limit: int = 5, offset: int = 0):
    """Return one newest-first page and the user's total transaction count."""
    safe_limit = max(1, min(int(limit), 100))
    safe_offset = max(0, int(offset))
    total = await session.scalar(
        select(func.count(Transaction.id)).where(Transaction.user_id == user_id)
    )
    rows = await session.scalars(
        select(Transaction).where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(safe_limit).offset(safe_offset)
    )
    return list(rows), int(total or 0)


async def update_transaction(session, user_id: int, transaction_id: int, amount: Decimal,
                             currency: str, category: str, note: str):
    item = await get_transaction(session, user_id, transaction_id)
    if item is None:
        return False
    category_name = category.strip()[:64]
    if currency not in ("MMK", "THB") or not category_name:
        raise ValueError("Invalid currency or category")
    item.amount = amount
    item.currency = currency
    item.category = category_name
    item.note = note.strip()[:500]
    existing = await session.scalar(
        select(Category).where(
            Category.user_id == user_id, Category.kind == item.kind, Category.name == category_name
        )
    )
    if existing is None:
        session.add(Category(user_id=user_id, name=category_name, kind=item.kind))
    await session.commit()
    return True


async def delete_transaction(session, user_id: int, transaction_id: int):
    item = await get_transaction(session, user_id, transaction_id)
    if item is None:
        return False
    await session.delete(item)
    await session.commit()
    return True


async def summary(session, user_id: int, start: datetime, end: datetime):
    rows = await session.execute(
        select(Transaction.kind, Transaction.currency, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.created_at >= start,
            Transaction.created_at < end,
        )
        .group_by(Transaction.kind, Transaction.currency)
        .order_by(Transaction.kind, Transaction.currency)
    )
    return list(rows)


def excel_file(items, timezone_info=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(["ID", "Date (Local)", "Type", "Amount", "Currency", "Category", "Note"])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="34495E")
    for item in items:
        created = item.created_at
        if created and timezone_info:
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            created = created.astimezone(timezone_info)
        ws.append([
            item.id, created.isoformat() if created else "", item.kind,
            float(item.amount), item.currency, item.category, item.note,
        ])
    ws.freeze_panes = "A2"
    for col, width in {"A":10, "B":32, "C":12, "D":16, "E":12, "F":22, "G":40}.items():
        ws.column_dimensions[col].width = width
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output

async def lifetime_summary(session, user_id: int):
    rows = await session.execute(
        select(Transaction.kind, Transaction.currency, func.sum(Transaction.amount))
        .where(Transaction.user_id == user_id)
        .group_by(Transaction.kind, Transaction.currency)
        .order_by(Transaction.kind, Transaction.currency)
    )
    return list(rows)


async def set_budget(session, user_id: int, currency: str, period: str, limit_amount: Decimal):
    if currency not in ("MMK", "THB") or period not in ("daily", "monthly"):
        raise ValueError("Invalid budget currency or period")
    if limit_amount <= 0:
        raise ValueError("Budget must be greater than zero")
    budget = await session.scalar(
        select(Budget).where(
            Budget.user_id == user_id,
            Budget.currency == currency,
            Budget.period == period,
        )
    )
    if budget is None:
        budget = Budget(
            user_id=user_id, currency=currency, period=period,
            limit_amount=limit_amount,
        )
        session.add(budget)
    else:
        budget.limit_amount = limit_amount
    await session.commit()
    return budget


async def get_user_budgets(session, user_id: int):
    rows = await session.scalars(
        select(Budget).where(Budget.user_id == user_id)
        .order_by(Budget.period, Budget.currency)
    )
    return list(rows)


async def budget_progress(session, user_id: int, currency: str, period: str,
                          start: datetime, end: datetime):
    budget = await session.scalar(
        select(Budget).where(
            Budget.user_id == user_id,
            Budget.currency == currency,
            Budget.period == period,
        )
    )
    if budget is None:
        return None
    spent = await session.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id,
            Transaction.kind == "expense",
            Transaction.currency == currency,
            Transaction.created_at >= start,
            Transaction.created_at < end,
        )
    )
    return budget.limit_amount, Decimal(spent or 0)

async def category_summary(session, user_id: int, start: datetime, end: datetime):
    rows = await session.execute(
        select(Transaction.kind, Transaction.currency, Transaction.category, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.created_at >= start,
            Transaction.created_at < end,
        )
        .group_by(Transaction.kind, Transaction.currency, Transaction.category)
        .order_by(Transaction.kind, Transaction.currency, func.sum(Transaction.amount).desc())
    )
    return list(rows)


async def search_transactions(session, user_id: int, query: str, limit: int = 20):
    term = query.strip()[:80]
    if not term:
        return []
    pattern = f"%{term}%"
    rows = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            or_(Transaction.category.ilike(pattern), Transaction.note.ilike(pattern)),
        ).order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(limit)
    )
    return list(rows)


async def create_savings_goal(session, user_id: int, title: str, currency: str, target_amount: Decimal):
    clean_title = title.strip()[:100]
    if not clean_title or currency not in ("MMK", "THB") or target_amount <= 0:
        raise ValueError("Invalid savings goal")
    goal = SavingsGoal(
        user_id=user_id, title=clean_title, currency=currency,
        target_amount=target_amount, saved_amount=Decimal("0"),
    )
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    return goal


async def get_user_savings_goals(session, user_id: int):
    rows = await session.scalars(
        select(SavingsGoal).where(SavingsGoal.user_id == user_id)
        .order_by(SavingsGoal.created_at.desc(), SavingsGoal.id.desc())
    )
    return list(rows)


async def contribute_savings_goal(session, user_id: int, goal_id: int, amount: Decimal):
    if amount <= 0:
        raise ValueError("Contribution must be greater than zero")
    goal = await session.scalar(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id,
            SavingsGoal.user_id == user_id,
        )
    )
    if goal is None:
        return None
    goal.saved_amount += amount
    await session.commit()
    return goal


async def create_category(session, user_id: int, kind: str, name: str):
    clean_name = name.strip()[:64]
    if kind not in ("expense", "income") or not clean_name:
        raise ValueError("Invalid category type or name")
    existing = await session.scalar(
        select(Category).where(
            Category.user_id == user_id,
            Category.kind == kind,
            Category.name == clean_name,
        )
    )
    if existing is not None:
        return existing, False
    category = Category(user_id=user_id, kind=kind, name=clean_name)
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category, True


async def remove_category(session, user_id: int, kind: str, name: str):
    category = await session.scalar(
        select(Category).where(
            Category.user_id == user_id,
            Category.kind == kind,
            Category.name == name.strip(),
        )
    )
    if category is None:
        return False
    await session.delete(category)
    await session.commit()
    return True


def calculate_wallet_balance(opening_balance=0, income_total=0, expense_total=0, incoming_transfers=0, outgoing_transfers=0):
    return (
        Decimal(opening_balance or 0)
        + Decimal(income_total or 0)
        - Decimal(expense_total or 0)
        + Decimal(incoming_transfers or 0)
        - Decimal(outgoing_transfers or 0)
    )


async def get_wallet_balances(session, user_id: int):
    wallets = list(await session.scalars(
        select(Wallet).where(Wallet.user_id == user_id).order_by(Wallet.id)
    ))
    if not wallets:
        return []

    totals = {
        wallet.id: {"income": Decimal("0"), "expense": Decimal("0"),
                    "incoming": Decimal("0"), "outgoing": Decimal("0")}
        for wallet in wallets
    }
    transaction_rows = await session.execute(
        select(Transaction.wallet_id, Transaction.kind, func.sum(Transaction.amount))
        .where(Transaction.user_id == user_id, Transaction.wallet_id.is_not(None))
        .group_by(Transaction.wallet_id, Transaction.kind)
    )
    for wallet_id, kind, total in transaction_rows:
        if wallet_id in totals and kind in ("income", "expense"):
            totals[wallet_id][kind] = Decimal(total or 0)

    incoming_rows = await session.execute(
        select(WalletTransfer.to_wallet_id, func.sum(WalletTransfer.amount))
        .where(WalletTransfer.user_id == user_id)
        .group_by(WalletTransfer.to_wallet_id)
    )
    for wallet_id, total in incoming_rows:
        if wallet_id in totals:
            totals[wallet_id]["incoming"] = Decimal(total or 0)

    outgoing_rows = await session.execute(
        select(WalletTransfer.from_wallet_id, func.sum(WalletTransfer.amount))
        .where(WalletTransfer.user_id == user_id)
        .group_by(WalletTransfer.from_wallet_id)
    )
    for wallet_id, total in outgoing_rows:
        if wallet_id in totals:
            totals[wallet_id]["outgoing"] = Decimal(total or 0)

    return [
        (
            wallet,
            calculate_wallet_balance(
                wallet.opening_balance,
                totals[wallet.id]["income"],
                totals[wallet.id]["expense"],
                totals[wallet.id]["incoming"],
                totals[wallet.id]["outgoing"],
            ),
        )
        for wallet in wallets
    ]

async def get_wallet_balance(session, user_id: int, wallet_id: int):
    rows = await get_wallet_balances(session, user_id)
    return next((balance for wallet, balance in rows if wallet.id == wallet_id), None)
