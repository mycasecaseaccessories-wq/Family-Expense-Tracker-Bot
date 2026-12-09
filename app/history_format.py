from collections import defaultdict
from datetime import datetime, timedelta, timezone


CATEGORY_ICONS = {
    "စားသောက်": "🍜",
    "အစားအသောက်": "🍜",
    "သွားလာ": "🚕",
    "shopping": "🛍️",
    "ဝယ်ယူ": "🛍️",
    "အိမ်": "🏠",
    "ကျန်းမာ": "🏥",
    "လစာ": "💼",
    "လုပ်ငန်း": "🏪",
    "အခြား": "📌",
}


def category_icon(name: str) -> str:
    lowered = name.casefold()
    for keyword, icon in CATEGORY_ICONS.items():
        if keyword.casefold() in lowered:
            return icon
    return "📂"


def local_created_at(item, timezone_info):
    created = item.created_at
    if created is None:
        return None
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created.astimezone(timezone_info)


def build_history_view(items, timezone_info, now=None):
    """Return a readable date/category-grouped history message and detail-button labels."""
    local_now = now or datetime.now(timezone_info)
    today = local_now.date()
    yesterday = today - timedelta(days=1)
    grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    button_rows = []

    for item in items:
        created = local_created_at(item, timezone_info)
        if created is None:
            continue
        grouped[created.date()][item.kind][item.currency][item.category].append((created, item))
        button_rows.append((
            f"#{item.id} · {created:%I:%M %p} · {item.amount:,.0f} {item.currency} · {item.category[:12]}",
            item.id,
        ))

    if not grouped:
        return "📋 မှတ်တမ်း မရှိသေးပါ။", []

    lines = ["📋 ငွေကြေးမှတ်တမ်း", "ရက်စွဲ · Category · အချိန်အလိုက် စီထားသည်"]
    for day in sorted(grouped, reverse=True):
        if day == today:
            day_label = f"ဒီနေ့ · {day:%d %b %Y}"
        elif day == yesterday:
            day_label = f"မနေ့က · {day:%d %b %Y}"
        else:
            day_label = day.strftime("%d %b %Y (%A)")
        lines.extend(["", f"📅 {day_label}", "━━━━━━━━━━━━━━"])

        for kind in ("expense", "income"):
            currencies = grouped[day].get(kind, {})
            for currency in ("MMK", "THB"):
                categories = currencies.get(currency, {})
                if not categories:
                    continue
                total = sum(
                    (item.amount for entries in categories.values() for _, item in entries),
                    start=0,
                )
                kind_label = "💸 အသုံးစရိတ်" if kind == "expense" else "💰 ဝင်ငွေ"
                lines.append(f"{kind_label}: {total:,.2f} {currency}")
                ordered_categories = sorted(
                    categories.items(),
                    key=lambda pair: sum((item.amount for _, item in pair[1]), start=0),
                    reverse=True,
                )
                for category, entries in ordered_categories:
                    category_total = sum((item.amount for _, item in entries), start=0)
                    lines.append(
                        f"  {category_icon(category)} {category} · {category_total:,.2f} {currency}"
                    )
                    for created, item in sorted(entries, key=lambda pair: pair[0], reverse=True):
                        note = f" · {item.note[:35]}" if getattr(item, "note", "") else ""
                        lines.append(
                            f"     {created:%I:%M %p} · #{item.id} · {item.amount:,.2f}{note}"
                        )

    lines.extend(["", "━━━━━━━━━━━━━━", "မှတ်တမ်းတစ်ခုကို Button နှိပ်ပြီး အသေးစိတ်ကြည့်ရန်၊ ပြင်ရန် သို့မဟုတ် ဖျက်ရန် ရွေးပါ။"])
    return "\n".join(lines), button_rows
