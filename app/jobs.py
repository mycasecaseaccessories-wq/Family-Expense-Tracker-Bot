import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select

from app.db import Transaction
from app.extended_db import RecurringSchedule, UserPreference
from app.scheduling import next_run_at


async def run_background_jobs(bot, sessions, timezone_info):
    while True:
        try:
            now = datetime.now(timezone.utc)
            recurring_notifications = []
            async with sessions() as session:
                due = list(await session.scalars(
                    select(RecurringSchedule)
                    .where(
                        RecurringSchedule.active.is_(True),
                        RecurringSchedule.next_run_at <= now,
                    )
                    .order_by(RecurringSchedule.next_run_at, RecurringSchedule.id)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                ))
                for row in due:
                    session.add(Transaction(
                        user_id=row.user_id,
                        kind=row.kind,
                        amount=row.amount,
                        currency=row.currency,
                        category=row.category,
                        note=row.note,
                    ))
                    row.next_run_at = next_run_at(row.frequency, row.next_run_at)
                    recurring_notifications.append((
                        row.user_id,
                        f"🔁 Recurring: {row.amount:,.2f} {row.currency} — {row.category}",
                    ))
                await session.commit()

            # Notify only after the database transaction has committed.
            for user_id, message_text in recurring_notifications:
                try:
                    await bot.send_message(user_id, message_text)
                except Exception:
                    logging.exception("Could not notify recurring transaction user_id=%s", user_id)

            local = datetime.now(timezone_info)
            if local.day == 1 and local.hour == 8:
                report_month = (local.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
                month_end = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                month_start = (month_end - timedelta(days=1)).replace(day=1)
                async with sessions() as session:
                    prefs = list(await session.scalars(
                        select(UserPreference)
                        .where(
                            UserPreference.monthly_report_enabled.is_(True),
                            UserPreference.report_day == 1,
                            or_(UserPreference.last_report_month.is_(None), UserPreference.last_report_month != report_month),
                        )
                        .with_for_update()
                    ))
                    for pref in prefs:
                        rows = await session.execute(
                            select(Transaction.kind, Transaction.currency, func.sum(Transaction.amount))
                            .where(
                                Transaction.user_id == pref.user_id,
                                Transaction.created_at >= month_start,
                                Transaction.created_at < month_end,
                            )
                            .group_by(Transaction.kind, Transaction.currency)
                        )
                        lines = [f"📊 {report_month} Monthly Report"]
                        lines.extend(
                            f"{kind}: {total:,.2f} {currency}"
                            for kind, currency, total in rows
                        )
                        try:
                            await bot.send_message(pref.user_id, "\n".join(lines))
                            pref.last_report_month = report_month
                        except Exception:
                            logging.exception("Could not send monthly report user_id=%s", pref.user_id)
                    await session.commit()
        except Exception:
            logging.exception("Background job iteration failed")
        await asyncio.sleep(60)
