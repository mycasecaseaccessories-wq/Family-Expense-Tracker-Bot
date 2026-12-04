# VPS Deployment Runbook

This runbook deploys the `feature/complete-roadmap` branch after the owner approves the PR. It does not require replacing the VPS `.env` file or deleting Docker volumes.

## Preconditions

- Ubuntu VPS with Docker Engine and Docker Compose plugin installed.
- Existing project directory and its current `.env` file.
- Telegram bot token available only in the VPS `.env`.
- Confirm `ADMIN_USER_IDS=2122610316` in the VPS `.env`.
- Confirm the database name, user, password, and connection URL match the existing deployment.
- Never paste `.env`, bot token, database password, or VPS credentials into chat or GitHub.

## 1. Inspect current deployment and create backup

Run from the project directory:

```bash
pwd
docker compose ps
docker compose logs --tail=100 bot
docker compose exec -T db pg_isready
mkdir -p backups
bash scripts/backup_database.sh
ls -lh backups/
```

Copy the newest verified backup to secure storage outside this VPS before a production migration. The built-in backup script is local-only.

## 2. Update source without touching secrets or volumes

```bash
git status --short
git fetch origin
git checkout feature/complete-roadmap
git pull --ff-only origin feature/complete-roadmap
```

If `git status --short` shows local changes, stop and inspect them before pulling. Do not overwrite or recreate `.env`.

## 3. Validate configuration and build

```bash
test -f .env
grep -E '^(BOT_TOKEN|DATABASE_URL|POSTGRES_PASSWORD|ADMIN_USER_IDS|TIMEZONE)=' .env | sed 's/=.*/=<set>/'
docker compose config --quiet
docker compose build --pull bot
```

Do not print the real secret values. Make sure `ADMIN_USER_IDS` includes the owner's Telegram numeric ID and that `DATABASE_URL` points to the existing `db` service/database.

## 4. Apply migration and start

The bot container runs `alembic upgrade head` before starting polling. This command preserves named volumes. Do not run `docker compose down -v`.

```bash
docker compose up -d
docker compose ps
docker compose logs --tail=150 bot
docker compose exec -T db pg_isready
```

If the bot exits, do not repeatedly restart it. Capture the error logs and stop for diagnosis. Do not delete the database volume.

## 5. Verify database migration and backup schedule

```bash
docker compose exec -T bot alembic current
crontab -l
systemctl status cron --no-pager
ls -lh backups/
```

If the backup cron is not installed, install it once:

```bash
sudo bash scripts/install_backup_cron.sh
crontab -l
```

The scheduled backup is local to the VPS. Configure encrypted off-site copies and complete a restore drill before treating the service as production-ready.

## 6. Live Telegram smoke test

From the owner's Telegram account, test:

1. `/start` and `/help`.
2. Add one small test expense in MMK and one in THB; verify each appears only in its own currency totals.
3. Run `/today`, `/month`, `/history`, and `/export`.
4. Test edit and delete using a disposable test record.
5. Test `/wallets`, `/recurring`, and `/debt` with test data only.
6. Send a receipt photo and confirm `/receipts` returns it.
7. Test `/admin` as the configured admin and confirm a normal user is denied.

Remove test records after verification. Do not test payment collection: checkout and payment approval are not implemented.

## Production limitations to resolve

- No checkout, payment collection, payment verification, refund flow, or automated paid-plan activation.
- Local database backups only until encrypted off-site backup is configured.
- Restore drill, live Telegram smoke tests, monitoring/alerting, rate limiting, and independent security review remain mandatory.
- Wallet transfer ledger does not reconcile wallet balances; debt repayments are tracked separately from income/expense totals.
- The product is per-user private tracking, not a shared family workspace.

**Never run `docker compose down -v`, delete `postgres_data`, or replace the existing `.env` during deployment.**
