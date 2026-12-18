from datetime import datetime, timezone

PAID_PLANS = frozenset({"plus", "pro", "family"})
KNOWN_PLANS = frozenset({"free", *PAID_PLANS})
PLUS_FEATURES = frozenset({
    "wallets", "debt", "recurring", "savings", "analytics",
    "excel_export", "receipts", "scheduled_reports",
})


def effective_plan(entitlement, now=None):
    now = now or datetime.now(timezone.utc)
    if entitlement is None:
        return "free"
    expiry = entitlement.expires_at
    if expiry is not None:
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= now:
            return "free"
    plan = (entitlement.plan or "free").lower()
    return plan if plan in KNOWN_PLANS else "free"


def has_feature(entitlement, feature, now=None):
    plan = effective_plan(entitlement, now)
    if feature not in PLUS_FEATURES:
        return True
    return plan in PAID_PLANS
