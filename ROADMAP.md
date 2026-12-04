# Upgrade Roadmap

This roadmap tracks shipped code separately from VPS rollout and production verification.

## Phase 1 — User Experience
- [x] Cancel button during add/edit flows
- [x] Quick MMK / THB selection
- [x] Quick per-user category selection with free-text custom category support
- [x] Review transaction details before saving
- [x] Lifetime dashboard with MMK and THB kept separate

## Phase 2 — Expense Management
- [x] Per-user daily and monthly budgets
- [x] 80% and 100% budget threshold warnings after expenses
- [x] Add and remove custom categories
- [x] Search transactions by category or note
- [ ] Recurring income and expense schedules
- [ ] Multiple wallets and explicit transfers between wallets

## Phase 3 — Reports
- [x] Current-month category breakdown
- [x] Daily and monthly income / expense summaries
- [x] Personal Excel export
- [ ] Date-range and category-filtered export
- [ ] Visual trend charts and savings-rate reporting

## Phase 4 — Security and Reliability
- [x] Redis-backed FSM state persistence across bot restarts
- [x] PostgreSQL data volume and Redis data volume
- [x] Verified local compressed database backup script
- [x] Daily 02:00 Asia/Yangon backup cron installer
- [x] PostgreSQL integration tests for registration, user isolation, budgets, savings and search
- [ ] Encrypted off-site backup destination and tested restore procedure
- [ ] Alembic migration workflow
- [ ] Error monitoring, rate limits and operational alerts

## Phase 5 — Advanced Features
- [x] Personal savings goals and contributions
- [ ] Debt and loan tracking
- [ ] Receipt photo attachment and retrieval
- [ ] Scheduled monthly report delivery
- [ ] Advanced multi-wallet net-worth reporting

## Deployment checklist
- [ ] Pull latest main on the VPS
- [ ] Create and verify a database backup before upgrading
- [ ] Start Redis and rebuild the bot without deleting existing volumes
- [ ] Confirm PostgreSQL and Redis are healthy
- [ ] Test /start, expense confirmation, income, reports, budget, search and savings
- [ ] Install the backup cron and verify the first backup file
- [ ] Configure off-site backups before production use

Never run docker compose down -v during deployment; it deletes named data volumes.


## Phase 10 — Monetization Pilot Preparation
- [x] Approve Myanmar + international target markets
- [x] Approve subscription + lifetime revenue models
- [x] Add /plans command for proposed tiers
- [x] Add voluntary /pilot and /pilot_cancel interest registration
- [ ] Confirm Stars pricing and owner reward withdrawal eligibility
- [ ] Add Stars invoice, pre-checkout, successful-payment and refund handling
- [ ] Add subscription entitlements, expiry and lifetime purchase records
- [ ] Publish Terms, Privacy and payment support policies
- [ ] Run invite-only paid pilot after test payments and compliance review
