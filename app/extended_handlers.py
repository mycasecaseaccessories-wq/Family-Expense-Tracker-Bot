from datetime import datetime, timedelta, timezone
from decimal import Decimal
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message, BufferedInputFile
from sqlalchemy import select
from app.db import Transaction
from app.extended_db import Wallet, WalletTransfer, RecurringSchedule, Debt, DebtPayment, Receipt, UserPreference, Entitlement, PlanPrice
from app.plans import has_feature, effective_plan
from app.services import parse_amount, excel_file, register_user, get_wallet_balances, get_wallet_balance
from app.scheduling import next_run_at
router=Router()
router.message.filter(F.chat.type=="private")

@router.message.middleware()
async def ensure_extended_user(handler, event, data):
 if event.from_user:
  await register_user(data["session"], event.from_user.id, event.from_user.first_name or "")
  raw = (event.text or "").strip()
  feature = None
  if event.photo or raw.startswith("/receipts"): feature = "receipts"
  elif raw.startswith(("/wallets", "/wallet_create", "/transfer")): feature = "wallets"
  elif raw.startswith(("/recurring",)): feature = "recurring"
  elif raw.startswith("/debt"): feature = "debt"
  elif raw.startswith("/export_range"): feature = "analytics"
  elif raw.startswith("/report_schedule"): feature = "scheduled_reports"
  if feature and event.from_user.id not in data["settings"].admin_user_ids:
   entitlement = await data["session"].get(Entitlement, event.from_user.id)
   if not has_feature(entitlement, feature):
    await event.answer("ဤလုပ်ဆောင်ချက်ကို Plus / Lifetime Plan ဖြင့် အသုံးပြုနိုင်ပါတယ်။")
    return None
 return await handler(event, data)

def uid(m): return m.from_user.id

@router.message(Command("wallets"))
async def wallets(m:Message,session):
 rows=await get_wallet_balances(session,uid(m))
 await m.answer("👛 Wallet များ (Opening Balance + linked transactions + transfers)\n"+("\n".join(f"#{w.id} {w.name} — လက်ကျန် {balance:,.2f} {w.currency}" for w,balance in rows) if rows else "မရှိသေးပါ") +"\nအသစ်: /wallet_create Cash MMK 0")

@router.message(Command("wallet_create"))
async def wallet_create(m:Message,session):
 p=(m.text or "").split(maxsplit=3)
 if len(p)<3 or p[2].upper() not in ("MMK","THB"):
  await m.answer("အသုံးပြုပုံ: /wallet_create Cash MMK [opening_balance]"); return
 try: amount=parse_amount(p[3]) if len(p)==4 and p[3]!="0" else Decimal("0")
 except ValueError as e: await m.answer(str(e)); return
 name=p[1][:64]
 if await session.scalar(select(Wallet).where(Wallet.user_id==uid(m),Wallet.name==name)):
  await m.answer("ဒီ Wallet ရှိပြီးသားပါ။"); return
 w=Wallet(user_id=uid(m),name=name,currency=p[2].upper(),opening_balance=amount)
 session.add(w); await session.commit()
 await m.answer(f"✅ Wallet #{w.id} ဖန်တီးပြီးပါပြီ။ {name} / {amount:,.2f} {w.currency}")

@router.message(Command("transfer"))
async def transfer(m:Message,session):
 p=(m.text or "").split(maxsplit=4)
 if len(p)<4 or not p[1].isdigit() or not p[2].isdigit():
  await m.answer("အသုံးပြုပုံ: /transfer FROM_ID TO_ID AMOUNT [မှတ်ချက်]"); return
 try: amount=parse_amount(p[3])
 except ValueError as e: await m.answer(str(e)); return
 a=await session.scalar(select(Wallet).where(Wallet.id==int(p[1]),Wallet.user_id==uid(m)))
 b=await session.scalar(select(Wallet).where(Wallet.id==int(p[2]),Wallet.user_id==uid(m)))
 if not a or not b or a.id==b.id or a.currency!=b.currency:
  await m.answer("Wallet နှစ်ခုလုံး သင့်ပိုင်ဖြစ်ပြီး Currency တူရပါမယ်။"); return
 balance=await get_wallet_balance(session,uid(m),a.id)
 if balance is None or amount>balance:
  await m.answer(f"လက်ကျန်ငွေ မလုံလောက်ပါ။ လက်ရှိလက်ကျန် {balance or Decimal('0'):,.2f} {a.currency}"); return
 session.add(WalletTransfer(user_id=uid(m),from_wallet_id=a.id,to_wallet_id=b.id,amount=amount,currency=a.currency,note=p[4] if len(p)>4 else ""))
 await session.commit(); await m.answer("✅ Wallet Transfer မှတ်တမ်းတင်ပြီးပါပြီ။")

@router.message(Command("recurring"))
async def recurring(m:Message,session):
 p=(m.text or "").split(maxsplit=6)
 if len(p)==1:
  rows=list(await session.scalars(select(RecurringSchedule).where(RecurringSchedule.user_id==uid(m),RecurringSchedule.active.is_(True))))
  await m.answer("🔁 Recurring\n"+("\n".join(f"#{x.id} {x.kind} {x.amount} {x.currency} {x.category} / {x.frequency}" for x in rows) if rows else "မရှိသေးပါ") +"\nအသစ်: /recurring add expense 5000 MMK monthly Food")
  return
 if len(p)==7 and p[1]=="add" and p[2] in ("expense","income") and p[4].upper() in ("MMK","THB") and p[5] in ("daily","weekly","monthly"):
  try: amount=parse_amount(p[3])
  except ValueError as e: await m.answer(str(e)); return
  row=RecurringSchedule(user_id=uid(m),kind=p[2],amount=amount,currency=p[4].upper(),frequency=p[5],category=p[6][:64],note="",next_run_at=next_run_at(p[5], datetime.now(timezone.utc)),active=True)
  session.add(row); await session.commit(); await m.answer(f"✅ Recurring #{row.id} ထည့်ပြီးပါပြီ။ ပထမဆုံး run ကို {row.next_run_at:%Y-%m-%d %H:%M} UTC သတ်မှတ်ထားပါတယ်။")
  return
 await m.answer("အသုံးပြုပုံ: /recurring add expense 5000 MMK monthly Food")

@router.message(Command("recurring_run"))
async def recurring_run(m:Message,session):
 rows=list(await session.scalars(select(RecurringSchedule).where(RecurringSchedule.user_id==uid(m),RecurringSchedule.active.is_(True),RecurringSchedule.next_run_at<=datetime.now(timezone.utc)).with_for_update(skip_locked=True)))
 count=0
 for row in rows:
  session.add(Transaction(user_id=row.user_id,kind=row.kind,amount=row.amount,currency=row.currency,category=row.category,note=row.note))
  row.next_run_at=next_run_at(row.frequency,row.next_run_at); count+=1
 await session.commit(); await m.answer(f"Due schedule processed: {count}")

@router.message(Command("debt"))
async def debt(m:Message,session):
 p=(m.text or "").split(maxsplit=5)
 if len(p)==1:
  rows=list(await session.scalars(select(Debt).where(Debt.user_id==uid(m),Debt.status=="open").order_by(Debt.id)))
  await m.answer("💳 Debt / Loan\n"+("\n".join(f"#{d.id} {d.direction} {d.person}: {d.outstanding:,.2f} {d.currency}" for d in rows) if rows else "Open debt မရှိပါ") +"\nအသစ်: /debt add borrowed KoAung MMK 50000\nပေးချေ: /debt pay ID AMOUNT")
  return
 if len(p)==6 and p[1]=="add" and p[2] in ("borrowed","lent") and p[4].upper() in ("MMK","THB"):
  try: amount=parse_amount(p[5])
  except ValueError as e: await m.answer(str(e)); return
  d=Debt(user_id=uid(m),direction=p[2],person=p[3][:100],currency=p[4].upper(),principal=amount,outstanding=amount,note="",status="open")
  session.add(d); await session.commit(); await m.answer(f"✅ Debt #{d.id} မှတ်တမ်းတင်ပြီးပါပြီ။"); return
 if len(p)==4 and p[1]=="pay" and p[2].isdigit():
  try: amount=parse_amount(p[3])
  except ValueError as e: await m.answer(str(e)); return
  d=await session.scalar(select(Debt).where(Debt.id==int(p[2]),Debt.user_id==uid(m),Debt.status=="open"))
  if not d or amount>d.outstanding: await m.answer("Debt မတွေ့ပါ သို့မဟုတ် ပေးချေငွေက ကျန်ငွေထက်များနေပါတယ်။"); return
  d.outstanding-=amount
  if d.outstanding==0: d.status="settled"
  session.add(DebtPayment(user_id=uid(m),debt_id=d.id,amount=amount)); await session.commit()
  await m.answer(f"✅ ပေးချေပြီးပါပြီ။ ကျန်ငွေ {d.outstanding:,.2f} {d.currency}"); return
 await m.answer("အသုံးပြုပုံ: /debt add borrowed KoAung MMK 50000 သို့မဟုတ် /debt pay ID AMOUNT")

@router.message(F.photo)
async def receipt_photo(m:Message,session):
 session.add(Receipt(user_id=uid(m),telegram_file_id=m.photo[-1].file_id,caption=(m.caption or "")[:500]))
 await session.commit(); await m.answer("🧾 Receipt ဓာတ်ပုံကို သိမ်းဆည်းပြီးပါပြီ။ /receipts ဖြင့် ပြန်ကြည့်နိုင်ပါတယ်။")

@router.message(Command("receipts"))
async def receipts(m:Message,session):
 rows=list(await session.scalars(select(Receipt).where(Receipt.user_id==uid(m)).order_by(Receipt.id.desc()).limit(20)))
 if not rows: await m.answer("Receipt မရှိသေးပါ။"); return
 for r in rows: await m.answer_photo(r.telegram_file_id,caption=f"Receipt #{r.id} {r.caption}")

@router.message(Command("export_range"))
async def export_range(m:Message,session,settings):
 p=(m.text or "").split()
 if len(p)!=3: await m.answer("အသုံးပြုပုံ: /export_range YYYY-MM-DD YYYY-MM-DD"); return
 try:
  start=datetime.fromisoformat(p[1]).replace(tzinfo=settings.timezone); end=datetime.fromisoformat(p[2]).replace(tzinfo=settings.timezone)+timedelta(days=1)
 except ValueError: await m.answer("ရက်စွဲပုံစံ မှားနေပါတယ်။"); return
 if end<=start: await m.answer("End date သည် Start date ထက် နောက်ကျရပါမယ်။"); return
 rows=list(await session.scalars(select(Transaction).where(Transaction.user_id==uid(m),Transaction.created_at>=start,Transaction.created_at<end).order_by(Transaction.created_at)))
 if not rows: await m.answer("သတ်မှတ်ရက်အတွင်း မှတ်တမ်းမရှိပါ။"); return
 data=excel_file(rows,settings.timezone)
 await m.answer_document(BufferedInputFile(data.read(),filename="expense_range.xlsx"),caption=f"{len(rows)} records")

@router.message(Command("report_schedule"))
async def report_schedule(m:Message,session):
 p=(m.text or "").split(); pref=await session.get(UserPreference,uid(m))
 if len(p)==2 and p[1].lower() in ("on","off"):
  if pref is None: pref=UserPreference(user_id=uid(m)); session.add(pref)
  pref.monthly_report_enabled=p[1].lower()=="on"; await session.commit()
  await m.answer("Monthly report "+("enabled" if pref.monthly_report_enabled else "disabled")); return
 await m.answer("အသုံးပြုပုံ: /report_schedule on သို့မဟုတ် off ")

@router.message(Command("myplan"))
async def myplan(m:Message,session):
 ent=await session.get(Entitlement,uid(m))
 if not ent: await m.answer("လက်ရှိ Plan: FREE"); return
 await m.answer(f"Plan: {effective_plan(ent).upper()}\nExpiry: {ent.expires_at or 'Lifetime / မကုန်ဆုံး'}")

@router.message(Command("admin"))
async def admin_panel(m:Message,session,settings):
 if uid(m) not in settings.admin_user_ids: await m.answer("⛔ Admin only"); return
 ents=list(await session.scalars(select(Entitlement).order_by(Entitlement.updated_at.desc()).limit(20)))
 prices=list(await session.scalars(select(PlanPrice).where(PlanPrice.active.is_(True))))
 await m.answer("🛠 Admin Panel\nEntitlements: "+str(len(ents))+"\nPrices: "+str(len(prices))+"\n/grant USER_ID plus DAYS\n/grant USER_ID lifetime 0\n/setprice plus monthly MMK 10000")

@router.message(Command("grant"))
async def grant(m:Message,session,settings):
 if uid(m) not in settings.admin_user_ids: await m.answer("⛔ Admin only"); return
 p=(m.text or "").split()
 if len(p)!=4 or not p[1].isdigit() or p[2] not in ("plus","lifetime","free") or (p[2]!="lifetime" and not p[3].isdigit()):
  await m.answer("အသုံးပြုပုံ: /grant USER_ID plus 30 သို့မဟုတ် /grant USER_ID lifetime 0"); return
 target_user=int(p[1])
 if p[2]=="plus" and int(p[3])<1:
  await m.answer("Plus သက်တမ်းသည် အနည်းဆုံး ၁ ရက် ဖြစ်ရပါမယ်။"); return
 expires=None if p[2] in ("lifetime","free") else datetime.now(timezone.utc)+timedelta(days=int(p[3]))
 await register_user(session,target_user,"Telegram User")
 ent=await session.get(Entitlement,target_user)
 if ent is None: ent=Entitlement(user_id=int(p[1])); session.add(ent)
 ent.plan=p[2]; ent.expires_at=expires; ent.granted_by=uid(m); await session.commit()
 await m.answer("✅ Entitlement update ပြီးပါပြီ။")

@router.message(Command("setprice"))
async def setprice(m:Message,session,settings):
 if uid(m) not in settings.admin_user_ids: await m.answer("⛔ Admin only"); return
 p=(m.text or "").split()
 if len(p)!=5 or p[1] not in ("plus","lifetime") or p[2] not in ("monthly","yearly","once") or p[3].upper() not in ("MMK","THB"):
  await m.answer("အသုံးပြုပုံ: /setprice plus monthly MMK 10000"); return
 try: amount=parse_amount(p[4])
 except ValueError as e: await m.answer(str(e)); return
 row=await session.scalar(select(PlanPrice).where(PlanPrice.plan==p[1],PlanPrice.term==p[2],PlanPrice.currency==p[3].upper()))
 if row is None: row=PlanPrice(plan=p[1],term=p[2],currency=p[3].upper(),amount=amount); session.add(row)
 else: row.amount=amount; row.active=True
 await session.commit(); await m.answer("✅ စျေးနှုန်းသတ်မှတ်ပြီးပါပြီ။")

@router.message(Command("plans"))
async def plans(m:Message,session):
 rows=list(await session.scalars(select(PlanPrice).where(PlanPrice.active.is_(True)).order_by(PlanPrice.plan,PlanPrice.term,PlanPrice.currency)))
 lines=["💎 Plans","FREE — Basic income / expense / reports / budgets"]
 lines.extend(f"{x.plan.upper()} {x.term}: {x.amount:,.2f} {x.currency}" for x in rows)
 await m.answer("\n".join(lines)+"\nဈေးနှုန်းနှင့် ဝယ်ယူမှုအတည်ပြုချက်ကို Admin မှ စီမံပါမည်။")

@router.message(Command("terms"))
async def terms(m:Message): await m.answer("Terms: ဤ Bot သည် ကိုယ်ပိုင်မှတ်တမ်းကိရိယာသာဖြစ်ပြီး Financial, tax သို့မဟုတ် legal advice မဟုတ်ပါ။")

@router.message(Command("privacy"))
async def privacy(m:Message): await m.answer("Privacy: User records are isolated by Telegram ID. Data export/deletion requests ကို Admin ထံ ဆက်သွယ်ပါ။")

@router.message(Command("support"))
@router.message(Command("paysupport"))
async def support(m:Message): await m.answer("Support အတွက် Bot Admin ကို ဆက်သွယ်ပါ။")
