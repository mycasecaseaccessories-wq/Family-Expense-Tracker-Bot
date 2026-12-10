# New VPS Deployment Runbook

This runbook deploys the approved `feature/button-first-ui` code to a new VPS while preserving the old VPS and its database for rollback. It does not require sharing secrets in chat.

## Safety rules

- Do not delete Docker volumes. Never run `docker compose down -v`.
- Never overwrite the old VPS `.env` or database.
- Never run two polling instances with the same Telegram bot token at the same time.
- Do not paste `.env`, Telegram bot token, database password, SSH private key, or VPS password into chat or GitHub.
- Keep the old VPS and its database intact until the new VPS passes all smoke tests.

## New VPS prerequisites

- Ubuntu 22.04 or 24.04 recommended.
- Docker Engine and Docker Compose plugin installed.
- Git and OpenSSH client installed.
- DNS/domain and firewall are not required for Telegram long polling; allow outbound HTTPS and DNS. Keep PostgreSQL and Redis private (do not publish their ports).
- A recent verified PostgreSQL backup copied securely from the old VPS.

## 1. Prepare the new VPS

Clone the release branch:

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
- `DATABASE_URL`: same password as `POSTGRES_PASSWORD`, using host `db`.
- `ADMIN_USER_IDS`: your Telegram numeric admin ID(s).
- `TIMEZONE=Asia/Yangon`.
- Keep the provided internal `REDIS_URL`.

Do not reuse the old database password unless you have a specific reason. Do not upload `.env` to GitHub.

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

Copy the newest `expense_tracker_*.sql.gz` backup securely to the new VPS, for example with `scp`. Do not send the backup through public chat channels.

## 3. Restore on the new VPS

Place the backup inside the new repository's `backups/` directory, then run:

```bash
mkdir -p backups
chmod 700 backups
bash scripts/restore_database.sh backups/expense_tracker_YYYYMMDDTHHMMSSZ.sql.gz
```

The restore script checks gzip integrity and refuses to restore over any database containing public tables. It never drops existing tables. If it refuses, stop and investigate; do not force it.

## 4. Start the new VPS bot

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=150 bot
docker compose exec -T bot alembic current
docker compose exec -T db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec -T redis redis-cli ping
```

The bot container applies Alembic migrations before polling. The expected migration head is `0004_transaction_wallet`.

If the bot exits, stop and inspect logs. Do not delete volumes or repeatedly restart it without diagnosis.

## 5. Install daily backups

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

1. `/start` and the button menu.
2. Add disposable MMK and THB income/expense records; verify the currencies remain separate.
3. Check Today, Monthly, History, Search, Dashboard and Excel export.
4. As a Plus/Lifetime user, create two wallets, add an opening balance, record a wallet-linked transaction, transfer funds, and verify both balances reconcile.
5. Test debt, recurring schedule, savings goal, receipt upload/view, monthly report toggle and date-range export.
6. Test edit/delete with disposable records.
7. Confirm the configured admin can access the Admin Panel and a normal user cannot.

Do not test real payment collection: no payment gateway, verification, refunds or automatic paid-plan activation are implemented. Purchase requests notify admins and require manual payment verification before a plan is granted.

## 7. Rollback

Keep the old VPS database and its `.env` unchanged. If the new VPS fails smoke testing:

1. Stop the new bot: `docker compose stop bot`.
2. Confirm the new bot is stopped.
3. Start the old bot on the old VPS: `docker compose start bot`.
4. Keep the new VPS database and logs for diagnosis.

Never run both bots simultaneously with the same token.

## Known scope limits

- Debt creation and repayments are tracked in a separate debt ledger; they are not automatically classified into income/expense totals.
- Receipt images store Telegram file IDs.
- Monitoring/alerting and encrypted off-site backup destination need host-specific configuration.
- The tracker isolates data by Telegram user ID; it is not a shared family workspace with shared household accounts.
