import asyncio, logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from app.db import Transaction
from app.extended_db import RecurringSchedule, UserPreference
async def run_background_jobs(bot,sessions,timezone_info):
 while True:
  try:
   now=datetime.now(timezone.utc)
   async with sessions() as session:
    due=list(await session.scalars(select(RecurringSchedule).where(RecurringSchedule.active.is_(True),RecurringSchedule.next_run_at<=now).limit(100)))
    for row in due:
     session.add(Transaction(user_id=row.user_id,kind=row.kind,amount=row.amount,currency=row.currency,category=row.category,note=row.note))
     row.next_run_at=row.next_run_at+{"daily":timedelta(days=1),"weekly":timedelta(days=7),"monthly":timedelta(days=30)}.get(row.frequency,timedelta(days=30))
     try: await bot.send_message(row.user_id,f"🔁 Recurring: {row.amount:,.2f} {row.currency} — {row.category}")
     except Exception: pass
    await session.commit()
   local=datetime.now(timezone_info)
   if local.day==1 and local.hour==8 and local.minute==0:
    async with sessions() as session:
     prefs=list(await session.scalars(select(UserPreference).where(UserPreference.monthly_report_enabled.is_(True),UserPreference.report_day==1)))
     month_end=local.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
     prev_end=month_end-timedelta(seconds=1)
     month_start=prev_end.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
     for pref in prefs:
      rows=await session.execute(select(Transaction.kind,Transaction.currency,func.sum(Transaction.amount)).where(Transaction.user_id==pref.user_id,Transaction.created_at>=month_start,Transaction.created_at<month_end).group_by(Transaction.kind,Transaction.currency))
      lines=["📊 ယခင်လ Monthly Report"]+[f"{kind}: {total:,.2f} {currency}" for kind,currency,total in rows]
      try: await bot.send_message(pref.user_id,"\n".join(lines))
      except Exception: pass
  except Exception: logging.exception("Background job iteration failed")
  await asyncio.sleep(60)
