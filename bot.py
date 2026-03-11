import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import settings
from service import init_db
import admin, presets, search, start
from access import AccessMiddleware
from scheduler import monitor_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

async def main() -> None:
    bot = Bot(
        token=settings.CLOTHES_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    dp.message.middleware(AccessMiddleware(admin_id=settings.ADMIN_ID))
    dp.callback_query.middleware(AccessMiddleware(admin_id=settings.ADMIN_ID))

    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(search.router)
    dp.include_router(presets.router)

    await init_db()
    logging.info("База данных инициализирована")
    logging.info("Бот запущен!")

    asyncio.create_task(monitor_loop(bot))

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())