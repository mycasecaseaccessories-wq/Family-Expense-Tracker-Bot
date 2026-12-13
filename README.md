# Family Expense Tracker Bot

Private-chat Telegram personal finance tracker. Personal records are scoped to the Telegram user ID; optional Family Workspaces use a separate shared ledger. MMK and THB balances are kept separate.

## Features

- Income and expense records, categories, daily/monthly summaries, budgets, history, search, edit/delete and exports.
- Wallets with opening balances, linked transactions and transfers.
- Debt/loan tracking, recurring schedules, savings goals, receipts and scheduled monthly reports.
- Button-first Telegram UI with private-chat navigation.
- Redis-backed FSM/event isolation, PostgreSQL persistence, Docker Compose and Alembic migrations.
- Family Workspace: Family Plan owner creates a workspace; members join with one-use invite codes; shared income/expense ledger, shared daily/monthly budgets, activity view, member management and owner-only budget controls.
- Admin membership console: plan catalog, configurable Stars prices, user lookup, payment history, manual complimentary/support grants, extensions, revocations and Stars refunds.

## Membership

Plans: Free, Plus, Pro and Family. Terms: 1, 3, 6 or 12 months. Prices are intentionally left unset until the owner configures them in the Admin Panel.

- Free: core personal income/expense tracking, summaries, history, categories and basic budget tools.
- Plus / Pro: paid feature access for wallets, debt, recurring schedules, savings goals, advanced analytics, Excel exports, receipts and scheduled reports.
- Family: paid features plus the shared Family Workspace. The Family Plan owner controls the workspace; invited members do not need to purchase their own Family Plan.
- Expired paid entitlements fall back to Free. An expired Family Plan owner entitlement locks shared workspace access but retains stored family data.

## Payments and manual administration

Memberships unlock digital functionality inside Telegram. User self-service purchases inside the bot must use Telegram Stars (XTR). The bot creates Stars invoices, validates pre-checkout, verifies successful-payment updates, prevents duplicate activation and records Telegram charge IDs for refunds. The bot also exposes payment support.

**KPay, Wave, bank-transfer and screenshot-based checkout are not included.** Telegram's digital-goods rules require Stars for digital services sold inside bots and Mini Apps. Admins can manually grant or extend access for complimentary, support or testing purposes; this is an administrative entitlement action, not an alternate payment checkout or approval flow for off-platform transfers.

Configure each plan's XTR price for 1/3/6/12 months in the Admin Panel before users can buy it. No default price is assumed or invented. Test payment flows in Telegram's dedicated test environment before enabling production sales.

## Admin operations

Set `ADMIN_USER_IDS` in the private VPS `.env` to comma-separated Telegram numeric IDs. Admins can:
- Create/edit/activate membership plans and set Stars prices.
- Search users, inspect entitlements and payment orders.
- Grant a plan for a specified number of days for complimentary/support/testing access, extend or revoke membership.
- Inspect Stars payment history and issue a confirmed Stars refund.
- Access the Family Workspace management tools through the owner role.

All admin actions must be performed by configured Telegram admin IDs. Never share bot tokens, database passwords, SSH keys or the `.env` file in chat or GitHub.

## Useful commands

- `/plans`, `/myplan`, `/terms`, `/privacy`, `/support`, `/paysupport`
- `/wallets`, `/wallet_create NAME MMK [OPENING_BALANCE]`, `/transfer FROM_ID TO_ID AMOUNT [NOTE]`
- `/recurring`, `/recurring_run`
- `/debt`, `/debt add borrowed PERSON MMK AMOUNT`, `/debt pay ID AMOUNT`
- Send a receipt photo to save it; `/receipts` lists recent receipts.
- `/export_range YYYY-MM-DD YYYY-MM-DD`
- `/report_schedule on|off`

## Database and migrations

Alembic migrations run automatically before the bot starts polling. The current migration head is `0007_family_workspace`. Always take and verify a PostgreSQL backup before applying migrations to an existing production database. Never run `docker compose down -v` on a data-bearing host.

## Deployment

See [VPS_DEPLOYMENT.md](VPS_DEPLOYMENT.md) for the safe VPS deployment, database backup/restore, smoke-test and rollback runbook. The approved integration branch is `feature/button-first-ui`; production deployment still requires a verified host backup, private environment configuration, database migration and live Telegram smoke tests.

## Tests

```bash
python -m compileall -q app tests
python -m unittest discover -s tests -v
```

GitHub Actions additionally validates PostgreSQL migrations, legacy-schema upgrade, backup/restore, Docker Compose and the production Docker image.

## Known operational requirements

- Configure XTR prices before enabling paid self-service checkout.
- Test Stars purchase/refund behavior in Telegram's test environment before production.
- Verify `BOT_TOKEN`, `ADMIN_USER_IDS`, database credentials and timezone on the target VPS.
- Configure encrypted off-site backups and operational monitoring separately; local backups alone are not off-site protection.
- Run only one active polling instance per bot token.
- Do not treat admin complimentary grants as a manual KPay/Wave payment method.
