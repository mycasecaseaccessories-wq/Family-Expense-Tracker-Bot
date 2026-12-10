from datetime import timezone


def local_created_at(item, timezone_info):
    created = item.created_at
    if created is None:
        return None
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created.astimezone(timezone_info)


def build_history_page(items, timezone_info, page, total_count, page_size=5):
    """Build a compact, paginated history view from newest-first transactions."""
    page_size = max(1, int(page_size))
    total_count = max(0, int(total_count))
    total_pages = max(1, (total_count + page_size - 1) // page_size)
    page = min(max(0, int(page)), total_pages - 1)

    if not items:
        return "📋 မှတ်တမ်း မရှိသေးပါ။", [], page, total_pages

    lines = ["📋 ငွေကြေးမှတ်တမ်း", f"နောက်ဆုံးမှတ်တမ်းများ · {total_count} ခု"]
    button_rows = []
    for item in items:
        created = local_created_at(item, timezone_info)
        if created is None:
            date_label = "ရက်စွဲမရှိ"
            time_label = "--:--"
        else:
            date_label = created.strftime("%d %b")
            time_label = created.strftime("%I:%M %p")
        kind_label = "💸" if item.kind == "expense" else "💰"
        lines.append(
            f"{kind_label} #{item.id} · {date_label} {time_label}\n"
            f"   {item.amount:,.2f} {item.currency} · {item.category}"
        )
        if getattr(item, "note", ""):
            lines.append(f"   မှတ်ချက်: {item.note[:60]}")

        button_label = f"#{item.id} · {item.amount:,.0f} {item.currency}"
        button_rows.append((button_label[:60], item.id))

    lines.extend(["", f"စာမျက်နှာ {page + 1} / {total_pages}"])
    return "\n".join(lines), button_rows, page, total_pages
