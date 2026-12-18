import asyncio
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage, RedisEventIsolation
from aiogram.types import TelegramObject
from app.config import load_settings
from app.db import make_db
from app.handlers import router
from app.extended_handlers import router as extended_router
from app.button_ui import router as button_router
from app.family_ui import router as family_router
from app.jobs import run_background_jobs
from app.middleware import UserRateLimitMiddleware

async def main():
    settings = load_settings()
    engine, sessions = make_db(settings.database_url)

    class SessionMiddleware:
        async def __call__(self, handler, event: TelegramObject, data: dict):
            async with sessions() as session:
                data["session"] = session
                data["settings"] = settings
                return await handler(event, data)

    bot = Bot(settings.bot_token)
    storage = RedisStorage.from_url(settings.redis_url)
    events_isolation = RedisEventIsolation.from_url(settings.redis_url)
    dp = Dispatcher(storage=storage, events_isolation=events_isolation)
    dp.update.middleware(SessionMiddleware())
    rate_limiter = UserRateLimitMiddleware(limit=12, window_seconds=10)
    dp.message.middleware(rate_limiter)
    dp.callback_query.middleware(rate_limiter)
    dp.include_router(router)
    dp.include_router(extended_router)
    dp.include_router(button_router)
    dp.include_router(family_router)
    worker = asyncio.create_task(run_background_jobs(bot, sessions, settings.timezone))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        await events_isolation.close()
        await dp.storage.close()
        await bot.session.close()
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
