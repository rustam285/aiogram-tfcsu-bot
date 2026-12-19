"""Подключение к SQLite: режим WAL, busy_timeout и схема БД (создаётся при первом запуске)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

BUSY_TIMEOUT_MS = 10000  # ≥ 5000 мс по ТЗ

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    telegram_id       INTEGER PRIMARY KEY,
    username          TEXT,
    full_name         TEXT    NOT NULL,
    role              TEXT    NOT NULL DEFAULT 'student'
                              CHECK (role IN ('student', 'admin')),
    group_id          INTEGER REFERENCES groups (id) ON DELETE SET NULL,
    reminders_enabled INTEGER NOT NULL DEFAULT 1 CHECK (reminders_enabled IN (0, 1)),
    reminder_time     TEXT    NOT NULL DEFAULT '07:00',
    registered_at     TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS lessons (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id     INTEGER NOT NULL REFERENCES groups (id) ON DELETE CASCADE,
    weekday      INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),   -- 1 = пн … 7 = вс
    week_number  INTEGER CHECK (week_number IN (1, 2)),              -- NULL = обе недели
    pair_number  INTEGER NOT NULL CHECK (pair_number BETWEEN 1 AND 8),
    subject      TEXT    NOT NULL,
    lesson_type  TEXT,
    room         TEXT,
    teacher      TEXT
);

CREATE TABLE IF NOT EXISTS homework (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id    INTEGER NOT NULL REFERENCES groups (id) ON DELETE CASCADE,
    subject     TEXT    NOT NULL,
    description TEXT    NOT NULL,
    due_date    TEXT    NOT NULL,                                    -- ГГГГ-ММ-ДД
    created_by  INTEGER REFERENCES users (telegram_id) ON DELETE SET NULL,
    created_at  TEXT    NOT NULL,
    is_done     INTEGER NOT NULL DEFAULT 0 CHECK (is_done IN (0, 1)),
    done_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_lessons_group_weekday ON lessons (group_id, weekday);
CREATE INDEX IF NOT EXISTS idx_homework_group_due ON homework (group_id, due_date);
"""


class Database:
    """Файл БД. Соединение открывается на каждый вызов: это дёшево и не блокирует event loop."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[aiosqlite.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = await aiosqlite.connect(self.path)
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        await db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            await db.close()

    async def init_schema(self) -> None:
        """Создаёт таблицы, если их ещё нет (идемпотентно)."""
        async with self.connect() as db:
            await db.executescript(SCHEMA)
            await db.commit()
