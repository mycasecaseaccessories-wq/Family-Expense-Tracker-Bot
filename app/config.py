import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    redis_url: str
    admin_user_ids: frozenset[int]
    timezone: ZoneInfo

def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is required")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    return Settings(
        bot_token=token,
        database_url=database_url,
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),
        admin_user_ids=frozenset(
            int(value.strip())
            for value in os.getenv("ADMIN_USER_IDS", "").split(",")
            if value.strip().isdigit()
        ),
        timezone=ZoneInfo(os.getenv("TIMEZONE", "Asia/Yangon")),
    )
