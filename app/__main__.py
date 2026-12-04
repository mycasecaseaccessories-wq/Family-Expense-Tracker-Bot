import asyncio
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import TelegramObject
from app.config import load_settings
from app.db import Base, make_db
from app.handlers import router

async def main():
    settings = load_settings()
    engine, sessions = make_db(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    class SessionMiddleware:
        async def __call__(self, handler, event: TelegramObject, data: dict):
            async with sessions() as session:
                data["session"] = session
                data["settings"] = settings
                return await handler(event, data)

    bot = Bot(settings.bot_token)
    dp = Dispatcher(storage=RedisStorage.from_url(settings.redis_url))
    dp.update.middleware(SessionMiddleware())
    dp.include_router(router)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await dp.storage.close()
        await bot.session.close()
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
