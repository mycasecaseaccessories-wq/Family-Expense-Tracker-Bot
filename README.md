# Family Expense Tracker Bot

Private-chat Telegram income and expense tracker. Each Telegram account has isolated records.

## Included features
- Telegram ID based automatic registration
- Private-chat-only message handlers (group chats are ignored)
- Separate per-user database records
- Income and expense records
- MMK and THB stored separately; no automatic exchange conversion
- Built-in categories and automatic saving of custom categories
- Daily and monthly summaries in the configured timezone
- Recent transaction history
- Edit amount, currency, category and note
- Delete with confirmation; ownership checked by Telegram user ID
- Personal XLSX export (up to the latest 10,000 records)
- /cancel to cancel an in-progress flow
- Quick currency and category selection buttons
- Review-before-save confirmation for new transactions
- Lifetime dashboard showing income, expense and balance separately for MMK and THB
- Per-user daily and monthly budgets in MMK or THB
- Budget warnings at 80% and 100% spending thresholds
- Current-month income and expense breakdown by category
- Private per-user search across transaction categories and notes
- Personal savings goals with target amounts and contributions
- User-owned custom category creation and deletion (historical transactions remain unchanged)

## Commands
- /start, /help, /plans, /pilot, /pilot_cancel
- /add or menu button: add expense
- /income or menu button: add income
- /today, /month
- /history, /categories, /category_add, /category_delete, /dashboard, /budget, /analytics, /search keyword, /goal
- /edit ID, /delete ID
- /budget to view budgets; /budget MMK monthly 500000 to set a limit
- /analytics to view current-month category breakdown
- /search keyword to find matching transaction records
- /goal add MMK 1000000 Emergency Fund to create a savings goal
- /goal contribute 1 50000 to add money to goal ID 1
- /category_add expense Food to create a category
- /category_delete expense Food to remove a category from the selectable list
- /export
- /cancel

## Setup
1. Create a bot with Telegram BotFather.
2. Copy .env.example to .env.
3. Set BOT_TOKEN, POSTGRES_PASSWORD, and ensure DATABASE_URL uses the same database name, username and password.
4. Set TIMEZONE=Asia/Yangon (or your preferred IANA timezone).
5. Run docker compose up --build -d.
6. Open the bot in Telegram and send /start.

## Testing
Run unit tests locally with:
    python -m pip install -r requirements.txt
    python -m pip install -r requirements-dev.txt
    python -m compileall -q app tests
    python -m unittest discover -s tests -v

A GitHub Actions workflow runs unit tests on pushes and pull requests.

## Monetization pilot
- `/plans` explains proposed Free, Plus and Lifetime plans.
- `/pilot` is an opt-in, non-payment pilot interest list; `/pilot_cancel` withdraws.
- Paid checkout is deliberately disabled until Stars pricing, terms, refund/support handling, and owner reward-withdrawal eligibility are confirmed.
- Digital services sold inside Telegram must use Telegram Stars (XTR): https://core.telegram.org/bots/payments-stars

## Security and operational notes
- The bot uses Telegram numeric user IDs, never usernames, for record ownership.
- Transaction read/update/delete queries include the authenticated user ID.
- Delete actions require confirmation and are re-authorized at deletion time.
- Do not commit .env, bot tokens, database passwords, or backups.
- The bot uses long polling and Redis-backed FSM storage; unfinished forms survive bot container restarts while Redis volume remains intact.
- Database schema creation uses SQLAlchemy create_all; a migration framework should be added before schema changes in production.
- Run `bash scripts/backup_database.sh` to create a verified local compressed PostgreSQL backup; the script retains the latest 14 days.
- Run `bash scripts/install_backup_cron.sh` to schedule a daily 02:00 Asia/Yangon local backup.
- Local backups are not off-site backups. Configure encrypted off-site backup storage and test restore before production use.

## Status
Source implementation and automated unit-test definitions are in the repository. Deployment and live Telegram/PostgreSQL end-to-end testing must still be completed on the VPS before production use.
