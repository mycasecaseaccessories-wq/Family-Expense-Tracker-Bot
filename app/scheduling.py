from calendar import monthrange
from datetime import datetime, timedelta


def next_run_at(frequency: str, previous: datetime) -> datetime:
    if frequency == "daily":
        return previous + timedelta(days=1)
    if frequency == "weekly":
        return previous + timedelta(days=7)
    if frequency == "monthly":
        year = previous.year + (1 if previous.month == 12 else 0)
        month = 1 if previous.month == 12 else previous.month + 1
        day = min(previous.day, monthrange(year, month)[1])
        return previous.replace(year=year, month=month, day=day)
    raise ValueError("Unsupported recurring frequency")
