# Family Expense Tracker Bot

A private-chat Telegram expense and income tracker with isolated per-user records, MMK/THB support, daily/monthly summaries, categories, editing/deleting, and Excel export.

## Stack
- Python 3.11
- aiogram 3
- PostgreSQL + SQLAlchemy async
- Docker Compose

## Features
- Telegram ID auto-registration
- Every transaction is scoped to the authenticated Telegram user
- Income and expense records in MMK or THB (kept as separate currencies)
- Daily and monthly reports
- Category management (built-in defaults)
- Edit and delete transactions
- Export personal transactions to XLSX
- No group-chat processing; private chats only

## Quick start
1. Create a Telegram bot with BotFather and copy its token.
2. Copy `.env.example` to `.env` and set `BOT_TOKEN` and a strong `POSTGRES_PASSWORD`.
3. Run `docker compose up --build -d`.
4. Open the bot in Telegram and send `/start`.

## Commands
- `/start` - register and show menu
- `/add` - add an income or expense
- `/today` - today's summary
- `/month` - current month's summary
- `/history` - recent transactions
- `/categories` - show categories
- `/export` - export your records to Excel
- `/cancel` - cancel the current action

## Security notes
- The bot accepts messages only in private chats.
- Telegram's numeric user ID is the account identity; usernames are not used for authorization.
- Database queries for transactions always include the authenticated `user_id`.
- Never commit `.env`, bot tokens, database passwords, or production backups.
- Configure a private backup destination before production use.

## Current status
This is the initial deployable MVP scaffold. Run tests and complete VPS-specific configuration before treating it as production-ready.
