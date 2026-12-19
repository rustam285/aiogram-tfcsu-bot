"""Приспособления pytest: временная база и сервисы с фиксированным «сегодня».

Файл лежит в корне проекта, поэтому `import services` работает и при `python -m pytest`,
и при запуске `pytest` из другой папки. Сеть и токен не нужны.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from datetime import date
from pathlib import Path
from typing import TypeVar
from zoneinfo import ZoneInfo

import pytest

import compat  # noqa: F401  -- должен загрузиться раньше aiogram, иначе импорт падает на Python 3.11
from aiogram import Bot

from config import Settings
from db.database import Database
from db.seed import seed_if_empty
from services import Services, create_services

T = TypeVar("T")

ADMIN_ID = 5
TODAY = date(2026, 12, 19)  # суббота; 14–19.12 — 2-я (чётная) неделя учебного года 2026/27
TEST_TIMEZONE = ZoneInfo("Asia/Yekaterinburg")


def run_async(coroutine: Awaitable[T]) -> T:
    """Выполняет корутину в свежем event loop — тесты остаются обычными синхронными функциями."""
    return asyncio.run(coroutine)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        bot_token="1:TEST",
        admin_id=ADMIN_ID,
        timezone=TEST_TIMEZONE,
        db_path=tmp_path / "bot.db",
        default_reminder_time="07:00",
    )


@pytest.fixture
def database(settings: Settings) -> Database:
    """Пустая база во временной папке с созданной схемой."""
    database = Database(settings.db_path)
    run_async(database.init_schema())
    return database


@pytest.fixture
def services(settings: Settings) -> Services:
    """Сервисы поверх временной базы с демо-данными; «сегодня» зафиксировано в TODAY."""

    async def prepare() -> Services:
        database = Database(settings.db_path)
        await database.init_schema()
        await seed_if_empty(database, TODAY)
        prepared = create_services(settings, database, Bot(settings.bot_token))
        prepared.today = lambda: TODAY
        return prepared

    return run_async(prepare())
