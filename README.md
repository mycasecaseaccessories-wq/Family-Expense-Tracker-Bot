# Family Expense Tracker Bot
Private-chat Telegram personal finance tracker. User data is isolated by Telegram numeric ID. MMK and THB are calculated separately.

## Core features
Income/expense, categories, daily/monthly summaries, history/edit/delete, XLSX export, budgets, analytics, search and savings goals. Redis FSM, PostgreSQL and Docker Compose are included.

## Button-first Telegram UI
The persistent main menu provides button navigation for income/expense, daily/monthly summaries, history, dashboard, search, reports, wallets, debt/loans, recurring schedules, receipts, budgets/savings, categories, membership and settings. Numeric/text inputs are used only where a value or note must be entered. Existing slash commands remain as administrative and compatibility fallbacks.

## Membership and feature access
Free includes core income/expense, summaries, history, categories and basic budget tools. Plus and Lifetime unlock wallets, debt tracking, recurring schedules, savings goals, advanced analytics, Excel exports, receipts and scheduled monthly reports. Expired Plus entitlements fall back to Free. Configured admins bypass feature gates. Purchases currently create an admin notification only; no payment checkout or payment verification is configured.

## Extended commands
- /wallets (opening balance only), /wallet_create NAME MMK [OPENING_BALANCE], /transfer FROM_ID TO_ID AMOUNT [NOTE] (transfer ledger only; no automatic balance reconciliation)
- /recurring, /recurring add expense 5000 MMK monthly Food, /recurring_run (manual due-run)
- /debt, /debt add borrowed PERSON MMK AMOUNT, /debt pay ID AMOUNT
- Send a receipt photo to save it; /receipts lists recent receipts.
- /export_range YYYY-MM-DD YYYY-MM-DD
- /report_schedule on|off (monthly report on day 1 at 08:00 configured timezone)
- /plans, /myplan, /terms, /privacy, /support
- Admin: /admin, /setprice plus monthly MMK 10000, /grant USER_ID plus 30 or /grant USER_ID lifetime 0

## Migrations and deployment
Alembic migrations run automatically before bot startup. The baseline migration uses create_all(checkfirst=True) to preserve existing tables and data; extended tables are added without dropping legacy data. Back up first. Never run docker compose down -v.

## Configuration
Set BOT_TOKEN, DATABASE_URL, POSTGRES_PASSWORD, TIMEZONE and REDIS_URL in private VPS .env. Set ADMIN_USER_IDS to comma-separated Telegram numeric IDs. Never commit .env or credentials.

## Backup
scripts/backup_database.sh creates a compressed local PostgreSQL dump and keeps 14 days. scripts/install_backup_cron.sh schedules daily local backups. Local backups are not off-site; configure encrypted off-site storage and test restore before production.

## Tests
python -m compileall -q app tests
python -m unittest discover -s tests -v
GitHub Actions runs tests on pushes and pull requests.

## Production limitations
This is a personal per-user tracker, not a shared family workspace. Receipts store Telegram file IDs. Wallet transfers are tracked separately and do not yet reconcile all transactions into wallet balances. Plan pricing and admin grants are available, and feature access is enforced for the current Free/Plus/Lifetime feature set. Purchase requests notify admins, but no payment checkout, payment verification, order approval records, screenshot verification or refund automation is enabled. Confirm current Telegram rules before selling digital services inside Telegram. VPS deployment, live Telegram tests, off-site backup, restore test, monitoring, rate limits and security review remain to be verified.
