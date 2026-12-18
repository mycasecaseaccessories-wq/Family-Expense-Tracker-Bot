# VPS Deployment and Release Runbook

This runbook deploys the approved `feature/button-first-ui` integration branch to a VPS while preserving the old VPS and database for rollback. It does not require sharing secrets in chat.

## Safety rules

- Do not delete Docker volumes. Never run `docker compose down -v`.
- Never overwrite the old VPS `.env` or database.
- Never run two polling instances with the same Telegram bot token at the same time.
- Do not paste `.env`, Telegram bot token, database password, SSH private key or VPS password into chat or GitHub.
- Keep the old VPS and its database intact until the new VPS passes all smoke tests.
- Take and verify a backup before applying migrations to production.

## New VPS prerequisites

- Ubuntu 22.04 or 24.04 recommended.
- Docker Engine, Docker Compose plugin, Git and OpenSSH client installed.
- Telegram long polling needs outbound HTTPS and DNS. A public domain is not required.
- PostgreSQL and Redis must remain on the private Docker network; do not publish their ports.
- Have a recent verified PostgreSQL backup copied securely from the old VPS.

## 1. Prepare the new VPS

Clone and check out the approved integration branch:

```bash
git clone https://github.com/mycasecaseaccessories-wq/Family-Expense-Tracker-Bot.git
cd Family-Expense-Tracker-Bot
git checkout feature/button-first-ui
git pull --ff-only origin feature/button-first-ui
cp .env.example .env
chmod 600 .env
nano .env
```

Set these values in the new VPS `.env`:

- `BOT_TOKEN`: the existing Telegram bot token.
- `POSTGRES_PASSWORD`: a new strong random password for the new VPS.
- `DATABASE_URL`: use the same password as `POSTGRES_PASSWORD`, with host `db`.
- `ADMIN_USER_IDS`: your Telegram numeric admin ID(s), comma-separated.
- `TIMEZONE=Asia/Yangon`.
- Keep the provided internal `REDIS_URL`.

Do not reuse the old database password unless there is a specific reason. Do not upload `.env` to GitHub.

Validate configuration and build the image without starting the bot:

```bash
docker compose config --quiet
docker compose build --pull bot
docker compose up -d db redis
```

Wait until PostgreSQL and Redis are healthy:

```bash
docker compose ps
docker compose exec -T db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec -T redis redis-cli ping
```

## 2. Final cutover backup from the old VPS

Choose a maintenance window. On the **old VPS**, run from the existing project directory:

```bash
docker compose stop bot
bash scripts/backup_database.sh
ls -lh backups/
```

The database remains running while the bot is stopped. This prevents new Telegram transactions during the final dump.

Copy the newest `expense_tracker_*.sql.gz` backup securely to the new VPS (for example, with `scp`). Do not send the backup through public chat channels.

## 3. Restore on the new VPS

Place the backup inside the new repository's `backups/` directory, then run:

```bash
mkdir -p backups
chmod 700 backups
bash scripts/restore_database.sh backups/expense_tracker_YYYYMMDDTHHMMSSZ.sql.gz
```

The restore script checks gzip integrity and refuses to restore over a database containing public tables. It never drops existing tables. If it refuses, stop and investigate; do not force it.

For a brand-new installation with no existing user data, skip the restore step and let the application create the schema through Alembic.

## 4. Start the new VPS bot and verify migrations

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=150 bot
docker compose exec -T bot alembic current
docker compose exec -T db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec -T redis redis-cli ping
```

The expected Alembic migration head is `0007_family_workspace`. The bot applies pending migrations before it starts polling.

If the bot exits, stop and inspect logs. Do not delete volumes or repeatedly restart it without diagnosis.

## 5. Install and verify daily backups

On the new VPS:

```bash
sudo bash scripts/install_backup_cron.sh
crontab -l
systemctl status cron --no-pager
bash scripts/backup_database.sh
ls -lh backups/
```

Backups are stored locally with restrictive permissions and a 14-day retention window. Configure a separate encrypted off-site destination and periodically test restoring into a fresh database; the local script alone is not off-site protection.

## 6. Telegram live smoke test

From the owner's Telegram account, test:

1. `/start`, the persistent button menu and private-chat navigation.
2. Add disposable MMK and THB income/expense records; verify currencies remain separate.
3. Check Today, Monthly, History, Search, Dashboard and Excel export.
4. Test wallet opening balances, wallet-linked transactions and transfers; verify both balances.
5. Test debt, recurring schedules, savings goals, receipt upload/view, monthly report settings and date-range export.
6. Test edit/delete using disposable records.
7. Confirm the configured admin can access Admin Panel and an ordinary user cannot.
8. As a Family Plan owner, create a Family Workspace, generate an invite, join from a second Telegram account, add shared income/expenses, configure a shared budget as owner and verify member access rules.
9. Verify removed members lose shared access and personal ledgers remain private.
10. Verify Free users can join an invited workspace but cannot create one; verify Family owner expiry locks shared data without deleting it.

### Membership and payment tests

- Membership catalog must show Free, Plus, Pro and Family.
- Prices are intentionally unset by default. Configure valid whole-number Telegram Stars (XTR) prices for 1/3/6/12 months in Admin Panel before self-service purchases are enabled.
- Use Telegram's dedicated test environment to test invoice creation, pre-checkout validation, successful-payment activation, duplicate update handling, order history, `/paysupport` and a confirmed Stars refund.
- Do not test with real Stars until test-environment flows and support/refund procedures have passed.
- Admin manual grants are for complimentary/support/testing access. They are not an alternate payment checkout. KPay, Wave, bank-transfer and screenshot-based payments must not be offered for digital membership sales inside the Telegram bot.

## 7. Rollback

Keep the old VPS database and its `.env` unchanged. If the new VPS fails smoke testing:

1. Stop the new bot: `docker compose stop bot`.
2. Confirm the new bot is stopped.
3. Start the old bot on the old VPS: `docker compose start bot`.
4. Keep the new VPS database and logs for diagnosis.

Never run both bots simultaneously with the same token.

## Known operational limits

- Family owner plan expiry locks workspace access but retains stored family data; verify renewal behavior during smoke testing.
- Debt creation and repayments are tracked in a separate debt ledger and are not automatically classified into income/expense totals.
- Receipt images store Telegram file IDs.
- Monitoring/alerting and encrypted off-site backup destination need host-specific configuration.
- Only one active polling instance should use a bot token at a time.
- Production deployment, real Telegram live payment tests and backup verification must be completed on the target host; GitHub CI success does not prove that the VPS is deployed.
