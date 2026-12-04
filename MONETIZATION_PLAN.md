# Monetization Plan

Status: Myanmar + international market selected; Subscription + Lifetime selected; opt-in pilot preparation started. Live payment processing and paid access remain disabled.

## Product position

A private-chat personal finance tracker for Myanmar-first users, with MMK and THB recorded separately. Current data is isolated per Telegram user. It is not yet a shared family workspace, so do not advertise or charge for shared family accounts until that capability is implemented and tested.

## Recommended business model: freemium subscription

Keep essential expense tracking useful for free users. Charge for convenience and advanced reporting, not for access to users' financial records.

### Free
- Income and expense recording
- Daily and monthly summaries
- Basic categories and transaction history
- Basic budget tracking

### Plus (proposed)
- Excel export
- More budgets and savings goals
- Advanced search and date-range reports
- Scheduled monthly summaries
- Longer history and additional analytics

### Premium (proposed, only after features exist)
- Multiple wallets and transfers
- Recurring transactions
- Debt and loan tracking
- Receipt attachments
- Advanced reports and priority support

### Family plan (future)
Only launch after shared family workspaces, member invitations, roles, consent, and per-member access controls are built and security-tested. The current application stores each Telegram user's records separately.

Prices are intentionally not set yet. The bot now exposes /plans, /pilot and /pilot_cancel. /pilot only records voluntary interest; it does not charge users or grant paid access. Validate willingness to pay and Telegram Stars purchase/payout availability before publishing prices.

## Telegram payment compliance

The bot's paid features are digital services delivered inside Telegram. For purchases made inside Telegram apps, use Telegram Stars (XTR) rather than MMK/THB bank-transfer or third-party payment buttons. Telegram's official documentation says digital goods and services inside bots must be paid in Stars, including where the seller also has a website.

Official references:
- https://core.telegram.org/bots/payments-stars
- https://telegram.org/tos/bot-developers
- https://core.telegram.org/api/subscriptions

Implementation flow:
1. Show plan, price in Stars, billing period, renewal terms, and cancellation details.
2. Require the user to accept Terms and Privacy Policy before checkout.
3. Create a Stars invoice with currency XTR.
4. Validate the plan, amount, user, and invoice payload in pre_checkout_query; answer within Telegram's required time limit.
5. Grant entitlements only after receiving and validating successful_payment.
6. Store Telegram payment charge ID, invoice payload, user ID, plan, amount, timestamps, subscription expiry, and refund/cancellation state.
7. Implement /terms, /privacy, /support, and /paysupport.
8. Implement refunds using Telegram's supported Stars refund flow and keep a dispute/audit record.
9. Implement subscription expiry and renewal handling. Telegram's documented recurring bot subscription period is currently 30 days.
10. Never trust a client-side button or pre-checkout alone as proof of payment.

## Revenue withdrawal and operational risk

Telegram's developer terms currently state a reward value of USD 0.013 per Star, subject to change. Stars may take up to 21 days to become eligible for rewards. Rewards are processed through Fragment, and Telegram warns that Fragment may not be available to users in some countries or regions. Confirm the owner's eligibility and a working withdrawal route before relying on Stars as business income.

Official reference: https://telegram.org/tos/bot-developers

Do not promise MMK or THB cash-out rates from Stars. Keep pricing, purchase costs, platform fees, refunds, taxes, and actual reward receipts as separate accounting values.

## Before charging the first customer

- [x] Select Myanmar + international as target markets
- [x] Select subscription + lifetime as revenue models
- [x] Add opt-in pilot interest commands (not a paid pilot)
- [ ] Confirm target market and test that target customers can buy Stars
- [ ] Confirm bot owner can access Fragment and withdraw rewards in their jurisdiction
- [ ] Finish database migrations before introducing subscription tables
- [ ] Add subscription, payment, entitlement, refund, and audit models
- [ ] Add idempotent payment handlers and webhook/polling tests
- [ ] Add subscription expiry and renewal tests
- [ ] Add Terms, Privacy Policy, Support, and payment support flows
- [ ] Add user data export/deletion request process
- [ ] Test payment in Telegram's dedicated test environment
- [ ] Run security review and restore test before production launch

## Suggested build order

1. Finish reliability: Alembic migrations, encrypted off-site backups, restore drill, monitoring, rate limits.
2. Finish product features: recurring transactions, wallets/transfers, date-filtered reports, debt/loans, receipts, scheduled reports.
3. Build billing foundation and entitlement checks behind a disabled feature flag.
4. Test Stars payments, refunds, cancellation, expiry, and support workflows.
5. Run an invite-only free/interest pilot first; publish paid plans only after prices, payout eligibility and customer demand are confirmed.
