# Roadmap — Family Expense Tracker Bot
## Implemented in source
- [x] Private Telegram bot, numeric-ID isolation, MMK/THB separation
- [x] Income/expense CRUD, categories, summaries, dashboard, budgets, analytics, search, Excel export, savings goals
- [x] Redis FSM, Docker/PostgreSQL volumes, local backup and cron installer
- [x] Alembic migration framework and extended schema
- [x] Wallet records and same-currency wallet transfers
- [x] Recurring income/expense schedules with background processing
- [x] Debt/loan records and repayment ledger
- [x] Receipt photo storage/retrieval using Telegram file IDs
- [x] Date-range export
- [x] Monthly report preferences and scheduled delivery
- [x] Admin allowlist, MMK/THB plan price configuration, manual entitlement grants
- [x] Terms, privacy, support and plan status commands
## Remaining before production
- [ ] Link transactions to wallets and reconcile wallet balances
- [ ] Category-filtered export and richer chart rendering
- [ ] Debt due-date reminders and receipt-to-transaction linking UX
- [ ] Compliant payment order/review flow only after payment rail and platform rules are confirmed
- [ ] Encrypted off-site backup destination and successful restore drill
- [ ] Error monitoring, alerting, abuse/rate limiting and security audit
- [ ] VPS migration/deployment and live Telegram end-to-end verification
- [ ] Confirm cron installation and first scheduled backup on VPS
## Deployment safety
Back up first. Do not run docker compose down -v. App startup runs Alembic upgrade head. Downgrades intentionally do not drop user data.
