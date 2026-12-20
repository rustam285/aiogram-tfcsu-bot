"""Точка входа бота «Расписание и домашние задания ЧелГУ».

`import main` не требует ни .env, ни токена: Bot() создаётся только внутри run(),
после того как load_settings() проверил .env. Запуск: python main.py (или start.bat).
"""

from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime

import compat  # noqa: F401  -- должен загрузиться раньше aiogram, иначе импорт падает на Python 3.11
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.types import BotCommand, BotCommandScopeChat

from config import ConfigError, Settings, load_settings
from db.database import Database
from db.seed import seed_if_empty
from dispatcher import create_dispatcher
from logging_setup import setup_logging
from services import Services, create_services

logger = logging.getLogger(__name__)

COMMANDS: tuple[tuple[str, str], ...] = (
    ("start", "Начать работу с ботом"),
    ("today", "Расписание на сегодня"),
    ("tomorrow", "Расписание на завтра"),
    ("week", "Расписание на неделю"),
    ("date", "Расписание на выбранную дату"),
    ("hw", "Домашние задания группы"),
    ("hw_add", "Добавить домашнее задание"),
    ("hw_done", "Отметить задание выполненным: /hw_done <id>"),
    ("hw_del", "Удалить задание: /hw_del <id>"),
    ("deadlines", "Ближайшие сроки сдачи"),
    ("settings", "Группа и утренние напоминания"),
    ("help", "Справка и список команд"),
    ("cancel", "Прервать начатый диалог"),
)
ADMIN_COMMANDS = COMMANDS + (("admin", "Панель администратора"),)


async def set_commands(bot: Bot, admin_id: int) -> None:
    """Меню команд в интерфейсе Telegram; /admin видно только главному администратору."""
    try:
        await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in COMMANDS])
        await bot.set_my_commands(
            [BotCommand(command=c, description=d) for c, d in ADMIN_COMMANDS],
            scope=BotCommandScopeChat(chat_id=admin_id),
        )
    except TelegramAPIError as e:
        logger.warning("Не удалось установить меню команд: %s", e)


async def run(settings: Settings) -> None:
    """Запускает бота: база, демо-данные, Bot и Dispatcher, затем long polling.

    В finally останавливает планировщик и закрывает сессию — при любом исходе.
    """
    db = Database(settings.db_path)
    await db.init_schema()
    today = datetime.now(settings.timezone).date()
    # Демо-данные создаются на любой пустой базе, не только «в разработке»:
    # удалили все группы — при следующем старте появятся снова.
    if await seed_if_empty(db, today):
        logger.info("База была пуста — созданы демо-данные (группы ТСПД-201 и ТСПД-202)")

    bot = Bot(token=settings.bot_token)
    services: Services = create_services(settings, db, bot)
    dp: Dispatcher = create_dispatcher(services)
    try:
        await set_commands(bot, settings.admin_id)
        await bot.delete_webhook(drop_pending_updates=False)  # работаем в режиме long polling
        await services.reminders.restore_all()
        services.reminders.start()
        logger.info("Бот запущен (long polling). Остановка — Ctrl+C.")
        # handle_as_tasks=False: обновления обрабатываются по очереди, как того требуют диалоги
        await dp.start_polling(bot, handle_as_tasks=False, polling_timeout=30, close_bot_session=False)
    finally:
        # Сначала планировщик (асинхронный shutdown дожидается остановки заданий):
        # его напоминания отправляются через сессию бота, закрывать её раньше нельзя.
        await services.reminders.shutdown()
        await bot.session.close()
        logger.info("Бот остановлен.")


def main() -> int:
    """Точка входа: логирование, чтение .env, запуск run().

    Код выхода: 0 — успешная остановка, 1 — ошибка конфигурации или токен не принят Telegram;
    start.bat передаёт его наружу.
    """
    setup_logging()
    # Selector-петля вместо Proactor (в Windows он по умолчанию с Python 3.8): известное обходное решение
    # для aiohttp, который на Proactor при выходе печатал «RuntimeError: Event loop is closed» (aiogram #863).
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        settings = load_settings()
    except ConfigError as e:
        logger.error("Ошибка конфигурации: %s", e)
        return 1
    try:
        asyncio.run(run(settings))
    except TelegramUnauthorizedError:
        logger.error(
            "Telegram не принял BOT_TOKEN. Получите токен у @BotFather и обновите .env."
        )
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
