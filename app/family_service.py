import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app.db import User
from app.extended_db import Entitlement
from app.family_db import FamilyBudget, FamilyGroup, FamilyInvite, FamilyMember, FamilyTransaction
from app.plans import effective_plan


MAX_FAMILY_MEMBERS = 6
INVITE_HOURS = 24
SUPPORTED_CURRENCIES = frozenset({"MMK", "THB"})
SUPPORTED_KINDS = frozenset({"expense", "income"})


def _utcnow():
    return datetime.now(timezone.utc)


def _hash_invite(code):
    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


async def has_family_entitlement(session, owner_user_id):
    entitlement = await session.get(Entitlement, owner_user_id)
    return effective_plan(entitlement) == "family"


async def get_family_context(session, user_id):
    member = await session.scalar(
        select(FamilyMember).where(
            FamilyMember.user_id == user_id,
            FamilyMember.status == "active",
        )
    )
    if member is None:
        return None, None, False
    family = await session.get(FamilyGroup, member.family_id)
    if family is None:
        return None, None, False
    entitled = await has_family_entitlement(session, family.owner_user_id)
    return family, member, entitled


async def create_family(session, owner_user_id, name):
    name = (name or "").strip()
    if not 2 <= len(name) <= 64:
        raise ValueError("Family အမည်ကို 2 မှ 64 လုံးအတွင်း ထည့်ပါ။")
    if not await has_family_entitlement(session, owner_user_id):
        raise PermissionError("Family Plan လိုအပ်ပါသည်။")
    await session.scalar(
        select(User.id).where(User.id == owner_user_id).with_for_update()
    )
    current = await session.scalar(
        select(FamilyMember).where(
            FamilyMember.user_id == owner_user_id,
            FamilyMember.status == "active",
        )
    )
    if current is not None:
        raise ValueError("သင်သည် Family Workspace တစ်ခုတွင် ပါဝင်ပြီးဖြစ်သည်။")
    family = FamilyGroup(name=name, owner_user_id=owner_user_id)
    session.add(family)
    await session.flush()
    previous = await session.scalar(
        select(FamilyMember).where(FamilyMember.user_id == owner_user_id)
    )
    if previous is None:
        session.add(FamilyMember(
            family_id=family.id, user_id=owner_user_id, role="owner", status="active"
        ))
    else:
        previous.family_id = family.id
        previous.role = "owner"
        previous.status = "active"
        previous.joined_at = _utcnow()
    await session.commit()
    return family


async def create_invite(session, user_id):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("အသုံးပြုနိုင်သော Family Workspace မရှိပါ။")
    if member.role != "owner":
        raise PermissionError("Family Owner သာ Invite Code ဖန်တီးနိုင်ပါသည်။")
    family = await session.scalar(
        select(FamilyGroup).where(FamilyGroup.id == family.id).with_for_update()
    )
    active_count = await session.scalar(
        select(func.count()).select_from(FamilyMember).where(
            FamilyMember.family_id == family.id,
            FamilyMember.status == "active",
        )
    ) or 0
    if active_count >= MAX_FAMILY_MEMBERS:
        raise ValueError(f"Family တစ်ခုတွင် အများဆုံး {MAX_FAMILY_MEMBERS} ဦးသာ ပါဝင်နိုင်ပါသည်။")
    pending_count = await session.scalar(
        select(func.count()).select_from(FamilyInvite).where(
            FamilyInvite.family_id == family.id,
            FamilyInvite.accepted_at.is_(None),
            FamilyInvite.revoked_at.is_(None),
            FamilyInvite.expires_at > _utcnow(),
        )
    ) or 0
    if pending_count >= 5:
        raise ValueError("အသုံးပြုနိုင်သော Invite Code 5 ခု ရှိပြီးသားပါ။")
    code = secrets.token_hex(6).upper()
    invite = FamilyInvite(
        family_id=family.id,
        token_hash=_hash_invite(code),
        created_by=user_id,
        expires_at=_utcnow() + timedelta(hours=INVITE_HOURS),
    )
    session.add(invite)
    await session.commit()
    return code, invite.expires_at


async def join_family(session, user_id, code):
    normalized = (code or "").strip().upper()
    if len(normalized) != 12 or any(ch not in "0123456789ABCDEF" for ch in normalized):
        raise ValueError("Invite Code သည် Hex စာလုံး/နံပါတ် 12 လုံး ဖြစ်ရပါမည်။")
    await session.scalar(
        select(User.id).where(User.id == user_id).with_for_update()
    )
    invite = await session.scalar(
        select(FamilyInvite).where(
            FamilyInvite.token_hash == _hash_invite(normalized),
            FamilyInvite.accepted_at.is_(None),
            FamilyInvite.revoked_at.is_(None),
            FamilyInvite.expires_at > _utcnow(),
        ).with_for_update()
    )
    if invite is None:
        raise ValueError("Invite Code မမှန်ပါ သို့မဟုတ် သက်တမ်းကုန်သွားပါပြီ။")
    current = await session.scalar(
        select(FamilyMember).where(
            FamilyMember.user_id == user_id,
            FamilyMember.status == "active",
        )
    )
    if current is not None:
        raise ValueError("သင်သည် Family Workspace တစ်ခုတွင် ပါဝင်ပြီးဖြစ်သည်။")
    family = await session.get(FamilyGroup, invite.family_id)
    if family is None or not await has_family_entitlement(session, family.owner_user_id):
        raise PermissionError("Family Owner ၏ Family Plan သက်တမ်း မရှိတော့ပါ။")
    family = await session.scalar(
        select(FamilyGroup).where(FamilyGroup.id == family.id).with_for_update()
    )
    active_count = await session.scalar(
        select(func.count()).select_from(FamilyMember).where(
            FamilyMember.family_id == family.id,
            FamilyMember.status == "active",
        )
    ) or 0
    if active_count >= MAX_FAMILY_MEMBERS:
        raise ValueError(f"Family တစ်ခုတွင် အများဆုံး {MAX_FAMILY_MEMBERS} ဦးသာ ပါဝင်နိုင်ပါသည်။")
    member = await session.scalar(
        select(FamilyMember).where(FamilyMember.user_id == user_id)
    )
    if member is None:
        member = FamilyMember(
            family_id=family.id, user_id=user_id, role="member", status="active"
        )
        session.add(member)
    else:
        member.family_id = family.id
        member.role = "member"
        member.status = "active"
        member.joined_at = _utcnow()
    invite.accepted_at = _utcnow()
    await session.commit()
    return family, member


async def list_family_members(session, family_id):
    return list(await session.scalars(
        select(FamilyMember).where(
            FamilyMember.family_id == family_id,
            FamilyMember.status == "active",
        ).order_by(FamilyMember.role, FamilyMember.joined_at)
    ))


async def remove_family_member(session, owner_user_id, target_user_id):
    family, member, entitled = await get_family_context(session, owner_user_id)
    if family is None or not entitled or member.role != "owner":
        raise PermissionError("Family Owner နှင့် Active Family Plan လိုအပ်ပါသည်။")
    if target_user_id == owner_user_id:
        raise ValueError("Owner ကိုယ်တိုင်ကို ဖယ်ရှား၍မရပါ။")
    target = await session.scalar(
        select(FamilyMember).where(
            FamilyMember.family_id == family.id,
            FamilyMember.user_id == target_user_id,
            FamilyMember.status == "active",
        ).with_for_update()
    )
    if target is None:
        raise ValueError("Family Member မတွေ့ပါ။")
    target.status = "removed"
    await session.commit()
    return target


async def leave_family(session, user_id):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None:
        raise ValueError("Family Workspace မရှိပါ။")
    if member.role == "owner":
        raise PermissionError("Owner သည် Member များကို ဖယ်ရှားခြင်း သို့မဟုတ် Owner Transfer ပြုလုပ်ပြီးမှ ထွက်နိုင်ပါသည်။")
    member.status = "left"
    await session.commit()
    return family


async def add_family_transaction(session, user_id, kind, amount, currency, category, note=""):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("Family Plan သက်တမ်းရှိသော Workspace မရှိပါ။")
    if kind not in SUPPORTED_KINDS:
        raise ValueError("Transaction အမျိုးအစား မမှန်ပါ။")
    if currency not in SUPPORTED_CURRENCIES:
        raise ValueError("Currency မမှန်ပါ။")
    amount = Decimal(str(amount))
    if not amount.is_finite() or amount <= 0:
        raise ValueError("ငွေပမာဏသည် သုညထက် ကြီးရပါမည်။")
    category = (category or "").strip()[:64]
    if not category:
        raise ValueError("Category ထည့်ပါ။")
    row = FamilyTransaction(
        family_id=family.id,
        created_by_user_id=user_id,
        kind=kind,
        amount=amount,
        currency=currency,
        category=category,
        note=(note or "").strip()[:500],
    )
    session.add(row)
    await session.commit()
    return row


async def get_family_transactions(session, user_id, limit=10):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("Family Plan သက်တမ်းရှိသော Workspace မရှိပါ။")
    rows = await session.scalars(
        select(FamilyTransaction).where(
            FamilyTransaction.family_id == family.id
        ).order_by(FamilyTransaction.created_at.desc()).limit(max(1, min(limit, 50)))
    )
    return family, list(rows)


async def set_family_budget(session, user_id, currency, period, limit_amount):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("Family Plan သက်တမ်းရှိသော Workspace မရှိပါ။")
    if member.role != "owner":
        raise PermissionError("Family Owner သာ Shared Budget သတ်မှတ်နိုင်ပါသည်။")
    if currency not in SUPPORTED_CURRENCIES:
        raise ValueError("Currency မမှန်ပါ။")
    if period not in {"daily", "monthly"}:
        raise ValueError("Budget Period မမှန်ပါ။")
    amount = Decimal(str(limit_amount))
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Budget Limit သည် သုညထက် ကြီးရပါမည်။")
    row = await session.scalar(
        select(FamilyBudget).where(
            FamilyBudget.family_id == family.id,
            FamilyBudget.currency == currency,
            FamilyBudget.period == period,
        )
    )
    if row is None:
        row = FamilyBudget(
            family_id=family.id,
            currency=currency,
            period=period,
            limit_amount=amount,
        )
        session.add(row)
    else:
        row.limit_amount = amount
    await session.commit()
    return row


async def get_family_budgets(session, user_id):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("Family Plan သက်တမ်းရှိသော Workspace မရှိပါ။")
    rows = await session.scalars(
        select(FamilyBudget).where(
            FamilyBudget.family_id == family.id
        ).order_by(FamilyBudget.currency, FamilyBudget.period)
    )
    return family, list(rows)


async def get_family_budget_spend(session, user_id, currency, period, local_timezone):
    family, member, entitled = await get_family_context(session, user_id)
    if family is None or not entitled:
        raise PermissionError("Family Plan သက်တမ်းရှိသော Workspace မရှိပါ။")
    if currency not in SUPPORTED_CURRENCIES or period not in {"daily", "monthly"}:
        raise ValueError("Budget Currency သို့မဟုတ် Period မမှန်ပါ။")
    now_local = datetime.now(local_timezone)
    if period == "daily":
        start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        start_local = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_local.astimezone(timezone.utc)
    now_utc = now_local.astimezone(timezone.utc)
    spent = await session.scalar(
        select(func.coalesce(func.sum(FamilyTransaction.amount), 0)).where(
            FamilyTransaction.family_id == family.id,
            FamilyTransaction.kind == "expense",
            FamilyTransaction.currency == currency,
            FamilyTransaction.created_at >= start_utc,
            FamilyTransaction.created_at <= now_utc,
        )
    )
    return Decimal(str(spent))
