# Family Expense Tracker Bot
Private-chat Telegram personal finance tracker. User data is isolated by Telegram numeric ID. MMK and THB are calculated separately.

## Core features
Income/expense, categories, daily/monthly summaries, history/edit/delete, budgets and search are core features. Savings goals, analytics and Excel exports are Plus/Lifetime features. Redis FSM with per-user event isolation, PostgreSQL, per-user Telegram burst limiting and Docker Compose are included.

## Button-first Telegram UI
The persistent main menu provides button navigation for income/expense, daily/monthly summaries, history, dashboard, search, reports, wallets, debt/loans, recurring schedules, receipts, budgets/savings, categories, membership and settings. Numeric/text inputs are used only where a value or note must be entered. Existing slash commands remain as administrative and compatibility fallbacks.

## Membership and feature access
Free includes core income/expense, summaries, history, categories and basic budget tools. Plus and Lifetime unlock wallets, debt tracking, recurring schedules, savings goals, advanced analytics, Excel exports, receipts and scheduled monthly reports. Expired Plus entitlements fall back to Free. Configured admins bypass feature gates. Purchases currently create an admin notification only; no payment checkout or payment verification is configured.

## Extended commands
- /wallets (reconciled balance: opening balance + linked income/expense + transfers), /wallet_create NAME MMK [OPENING_BALANCE], /transfer FROM_ID TO_ID AMOUNT [NOTE] (checks available balance)
- /recurring, /recurring add expense 5000 MMK monthly Food, /recurring_run (manual due-run)
- /debt, /debt add borrowed PERSON MMK AMOUNT, /debt pay ID AMOUNT
- Send a receipt photo to save it; /receipts lists recent receipts.
- /export_range YYYY-MM-DD YYYY-MM-DD
- /report_schedule on|off (monthly report on day 1 at 08:00 configured timezone)
- /plans, /myplan, /terms, /privacy, /support
- Admin: /admin, /setprice plus monthly MMK 10000, /grant USER_ID plus 30 or /grant USER_ID lifetime 0

See [VPS_DEPLOYMENT.md](VPS_DEPLOYMENT.md) for the old-to-new VPS cutover and rollback runbook.

## Migrations and new-VPS deployment
Alembic migrations run automatically before bot startup. The initial migration uses create_all(checkfirst=True) to preserve existing tables and data; later migrations add extended tables/columns without dropping legacy data. Always take and verify a backup before changing a live database. Never run docker compose down -v.

### Fresh VPS with an existing database backup
1. Install Docker Engine and the Docker Compose plugin; clone this repository and check out the approved release branch/commit.
2. Create the private .env from .env.example. Set a new strong POSTGRES_PASSWORD, matching DATABASE_URL password, BOT_TOKEN, TIMEZONE and ADMIN_USER_IDS. Never commit or paste .env.
3. Copy the latest verified .sql.gz backup into the repository's backups/ directory using a secure transfer.
4. Start only PostgreSQL: docker compose up -d db. Do not start the bot yet, so Alembic does not create tables before restore.
5. Run: bash scripts/restore_database.sh backups/expense_tracker_YYYYMMDDTHHMMSSZ.sql.gz. The script checks gzip integrity, requires the target database to be empty, and refuses to drop or overwrite existing tables.
6. Start the application: docker compose up -d --build. The bot container applies Alembic migrations before polling.
7. Verify: docker compose ps; docker compose logs --tail=100 bot; then test /start, a small transaction, /today, history, export and admin access in a private Telegram chat.
8. Install daily local backups: bash scripts/install_backup_cron.sh. Copy backups off-site securely and test a restore periodically.

### Fresh VPS without existing data
Skip steps 3–5 and start with docker compose up -d --build after configuring .env. The app will create the database schema through Alembic.

Do not point two active bot instances at the same Telegram bot token at once. Stop the old bot polling process only after the new deployment has been verified; retain the old VPS and its database backup until the new instance passes smoke tests.

## Configuration
Set BOT_TOKEN, DATABASE_URL, POSTGRES_PASSWORD, TIMEZONE and REDIS_URL in private VPS .env. Set ADMIN_USER_IDS to comma-separated Telegram numeric IDs. Never commit .env or credentials.

## Backup and restore
scripts/backup_database.sh creates an atomic, gzip-verified PostgreSQL SQL dump with restrictive file permissions and keeps 14 days of local backups. scripts/install_backup_cron.sh schedules daily backups at 02:00 Asia/Yangon. scripts/restore_database.sh restores only into an empty database and refuses to overwrite existing tables. Local backups are not off-site: securely copy them to independent storage and periodically perform a restore drill before relying on them.

## Tests
python -m compileall -q app tests
python -m unittest discover -s tests -v
GitHub Actions runs tests on pushes and pull requests.

## Production limitations
This is a personal per-user tracker, not a shared family workspace. Receipts store Telegram file IDs. Plan pricing and admin grants are available, and feature access is enforced for the current Free/Plus/Lifetime feature set. Purchase requests notify admins, but no payment checkout, payment verification, order approval records, screenshot verification or refund automation is enabled. Confirm current Telegram rules before selling digital services inside Telegram. New-VPS deployment and live Telegram smoke testing must still be performed on the target host. Local backup/restore is CI-tested; off-site backup destination and operational monitoring still require host-specific configuration. Telegram messages and callbacks have a 12-events-per-10-seconds per-user burst limit (admins are exempt); this in-process limiter assumes a single active bot instance.
