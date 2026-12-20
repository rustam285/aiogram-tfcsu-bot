"""Конфигурация бота: токен и параметры читаются из .env и нигде не хранятся в коде.

Модуль можно импортировать без .env (так делают тесты и `import main`):
проверка значений происходит только в load_settings(), которую вызывает main() при запуске.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
# На Windows для zoneinfo нужен пакет tzdata (есть в requirements.txt).
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"  # .env ищется рядом с config.py, а не в текущей папке запуска

# Значения по умолчанию для необязательных переменных .env (подробности — project.md, раздел 8.1).
DEFAULT_TIMEZONE = "Asia/Yekaterinburg"  # когда TIMEZONE в .env нет
DEFAULT_DB_PATH = "data/bot.db"  # когда DB_PATH нет; относительный путь — от папки проекта
DEFAULT_REMINDER_TIME = "07:00"  # когда переменной нет; действует только при регистрации

# Формат токена, который выдаёт @BotFather: <числовой id>:<латиница, цифры, «-» и «_»>.
_TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
_NUMBER_RE = re.compile(r"^[0-9]+$")  # ADMIN_ID — только цифры
# Ведущий ноль в часах не обязателен: «7:05» и «07:05» — одно и то же время.
_TIME_RE = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])$")


class ConfigError(Exception):
    """Ошибка в .env: текст исключения показывается пользователю без трейсбека."""


@dataclass(frozen=True)
class Settings:
    """Параметры из .env после проверки."""

    bot_token: str
    admin_id: int
    timezone: ZoneInfo
    db_path: Path
    default_reminder_time: str  # «ЧЧ:ММ»; применяется только при регистрации новых пользователей


def parse_hhmm(text: str) -> tuple[int, int]:
    """«07:30» → (7, 30). ValueError — если это не время в формате ЧЧ:ММ."""
    matched = _TIME_RE.fullmatch(text.strip())
    if not matched:
        raise ValueError(f"время «{text}» не в формате ЧЧ:ММ")
    return int(matched.group(1)), int(matched.group(2))


def _timezone(name: str) -> ZoneInfo:
    """Имя пояса IANA → ZoneInfo; неизвестное имя — ConfigError с подсказкой-примером."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as e:
        raise ConfigError(
            f"Неизвестный часовой пояс TIMEZONE={name!r}. Пример: {DEFAULT_TIMEZONE}."
        ) from e


def _db_path(raw: str) -> Path:
    """Путь к базе: пустая строка — DEFAULT_DB_PATH, относительный путь — от BASE_DIR."""
    path = Path(raw or DEFAULT_DB_PATH)
    return path if path.is_absolute() else BASE_DIR / path


def _reminder_time(raw: str) -> str:
    """Время напоминания: пустая строка — DEFAULT_REMINDER_TIME, остальное — к виду «ЧЧ:ММ»."""
    hour, minute = parse_hhmm(raw or DEFAULT_REMINDER_TIME)
    return f"{hour:02d}:{minute:02d}"


def load_dotenv_file() -> None:
    """Читает .env рядом с проектом (переменные окружения имеют приоритет)."""
    load_dotenv(ENV_FILE)


def read_db_path() -> Path:
    """Путь к файлу БД — нужен и боту, и seed-скрипту."""
    load_dotenv_file()
    return _db_path(os.getenv("DB_PATH", "").strip())


def read_timezone() -> ZoneInfo:
    """Часовой пояс проекта — нужен и боту, и seed-скрипту."""
    load_dotenv_file()
    return _timezone(os.getenv("TIMEZONE", "").strip() or DEFAULT_TIMEZONE)


def load_settings() -> Settings:
    """Собирает и проверяет настройки. Поднимает ConfigError с понятным текстом."""
    load_dotenv_file()

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise ConfigError(
            "Не задан BOT_TOKEN. Скопируйте .env.example в .env и укажите токен бота (выдаёт @BotFather)."
        )
    if not _TOKEN_RE.fullmatch(token):
        raise ConfigError("BOT_TOKEN выглядит некорректно: ожидается вид 1234567890:AAbc…")

    admin_raw = os.getenv("ADMIN_ID", "").strip()
    if not _NUMBER_RE.fullmatch(admin_raw):
        raise ConfigError("ADMIN_ID должен быть числом — Telegram ID главного администратора.")

    timezone = _timezone(os.getenv("TIMEZONE", "").strip() or DEFAULT_TIMEZONE)

    time_raw = os.getenv("DEFAULT_REMINDER_TIME", "").strip() or DEFAULT_REMINDER_TIME
    try:
        reminder_time = _reminder_time(time_raw)
    except ValueError as e:
        raise ConfigError(
            f"DEFAULT_REMINDER_TIME: {e}. Пример: {DEFAULT_REMINDER_TIME}."
        ) from e

    return Settings(
        bot_token=token,
        admin_id=int(admin_raw),
        timezone=timezone,
        db_path=_db_path(os.getenv("DB_PATH", "").strip()),
        default_reminder_time=reminder_time,
    )
