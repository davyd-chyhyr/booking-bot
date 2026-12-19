"""Точка входу: python main.py"""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from bot import build_router, reminder_loop
from config import ConfigError, settings_from_env
from db import Database
from service import BookingService


async def run() -> None:
    settings = settings_from_env()
    db = Database(settings.db_path)
    svc = BookingService(settings, db)

    bot = Bot(settings.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(build_router(svc, settings))

    await bot.set_my_commands(
        [
            BotCommand(command="book", description="Записатися"),
            BotCommand(command="my", description="Мої записи"),
        ]
    )
    reminders = asyncio.create_task(reminder_loop(bot, svc, settings))
    logging.info("Бот запущено: %s", settings.business_name)
    try:
        await dp.start_polling(bot)
    finally:
        reminders.cancel()
        await bot.session.close()
        db.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(run())
    except ConfigError as error:
        print(f"Помилка налаштувань: {error}")
        sys.exit(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
