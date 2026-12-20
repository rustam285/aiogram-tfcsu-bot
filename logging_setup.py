"""Логирование в консоль и файл logs/bot.log: уровень INFO, ротация 1 МБ, 5 старых файлов."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "bot.log"

_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging() -> None:
    """Настраивает корневой логгер (уровень INFO): файл с ротацией и вывод в консоль.

    Вызывается один раз при старте бота: повторный вызов добавил бы дублирующие хендлеры.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # консоль Windows: кириллица и emoji без ошибок кодировки
            stream.reconfigure(encoding="utf-8", errors="replace")

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(_FORMAT, datefmt="%d.%m.%Y %H:%M:%S")

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # Переполненный файл переименовывается в bot.log.1 … bot.log.5.
    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    # DEBUG-записи aiohttp.client о каждом long polling-запросе; WARNING отсекает шум,
    # даже если уровень корневого логгера понизят.
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
