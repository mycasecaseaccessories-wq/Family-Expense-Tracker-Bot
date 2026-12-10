from collections import defaultdict, deque
from time import monotonic

from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import CallbackQuery, Message


class UserRateLimitMiddleware(BaseMiddleware):
    """Single-process burst limiter for private Telegram messages and callbacks."""

    def __init__(self, limit: int = 12, window_seconds: float = 10.0):
        self.limit = limit
        self.window_seconds = window_seconds
        self._events = defaultdict(deque)
        self._last_cleanup = monotonic()

    def allow(self, user_id: int, now: float | None = None) -> bool:
        now = monotonic() if now is None else now
        events = self._events[user_id]
        while events and now - events[0] >= self.window_seconds:
            events.popleft()
        if len(events) >= self.limit:
            return False
        events.append(now)

        if now - self._last_cleanup >= 60:
            stale_before = now - self.window_seconds
            stale_users = [
                uid for uid, timestamps in self._events.items()
                if not timestamps or timestamps[-1] < stale_before
            ]
            for uid in stale_users:
                self._events.pop(uid, None)
            self._last_cleanup = now
        return True

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None or user.id in data["settings"].admin_user_ids:
            return await handler(event, data)
        if self.allow(user.id):
            return await handler(event, data)

        message = "လုပ်ဆောင်ချက်များကို အလွန်မြန်ဆန်စွာ ပို့နေပါတယ်။ ခဏစောင့်ပြီး ပြန်ကြိုးစားပါ။"
        if isinstance(event, CallbackQuery):
            await event.answer(message, show_alert=True)
        elif isinstance(event, Message):
            await event.answer(message)
        return None
