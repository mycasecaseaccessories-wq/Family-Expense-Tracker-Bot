# Monetization Plan
Status: Myanmar + international markets; Subscription + Lifetime model. Paid pilot is not offered. No checkout/payment processor is enabled.

## Plans
- Free: basic income/expense, categories, daily/monthly summaries and basic budgets.
- Plus: advanced export, recurring schedules, receipts, extended reports and scheduled reports.
- Lifetime: one-time lifetime entitlement for published features.
- Shared Family Plan is unavailable until shared workspaces, invitations, roles and access controls exist.

## Currency and pricing
Admin configures separate MMK and THB prices using /setprice plus monthly MMK 10000. No FX conversion is applied. Prices remain unset until configured.

## Access administration
/myplan shows entitlement. /grant USER_ID plus DAYS or /grant USER_ID lifetime 0 grants access manually. /admin is restricted to ADMIN_USER_IDS. These are entitlement administration commands only; they do not verify payment or process orders.

## Payment compliance
Before enabling in-bot checkout, review current Telegram Bot Developer Terms and Stars documentation for digital services. Do not add external-payment buttons or treat screenshots as proof of payment inside Telegram without confirming applicable rules. No payment collection, order submission, screenshot approval or refund automation is implemented.

## Launch requirements
Set prices, terms, renewal/refund policies; confirm platform compliance and payout eligibility; add a compliant payment flow with idempotency and audit; add data export/deletion; complete migrations, off-site backup, restore, monitoring, rate limits and security review.
