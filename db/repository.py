"""Репозитории: тонкие обёртки над SQL (группы, пользователи, пары, домашние задания).

Бизнес-логики здесь нет — только доступ к данным; проверки и права — в services/.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timezone
from typing import Any

import aiosqlite

from .database import Database
from .models import ROLE_ADMIN, ROLE_STUDENT, Group, Homework, Lesson, User

LESSON_FIELDS = ("weekday", "week_number", "pair_number", "subject", "lesson_type", "room", "teacher")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def _fetch_all(db: Database, sql: str, params: Sequence[Any] = ()) -> list[aiosqlite.Row]:
    async with db.connect() as conn:
        cursor = await conn.execute(sql, params)
        return list(await cursor.fetchall())


async def _fetch_one(db: Database, sql: str, params: Sequence[Any] = ()) -> aiosqlite.Row | None:
    async with db.connect() as conn:
        cursor = await conn.execute(sql, params)
        return await cursor.fetchone()


async def _insert(db: Database, sql: str, params: Sequence[Any]) -> int:
    """INSERT с коммитом; возвращает id новой строки."""
    async with db.connect() as conn:
        cursor = await conn.execute(sql, params)
        await conn.commit()
        return cursor.lastrowid


async def _execute(db: Database, sql: str, params: Sequence[Any] = ()) -> int:
    """UPDATE/DELETE с коммитом; возвращает число затронутых строк."""
    async with db.connect() as conn:
        cursor = await conn.execute(sql, params)
        await conn.commit()
        return cursor.rowcount


class GroupRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def get_all(self) -> list[Group]:
        rows = await _fetch_all(self.db, "SELECT id, name, created_at FROM groups ORDER BY name")
        return [Group(id=row["id"], name=row["name"], created_at=row["created_at"]) for row in rows]

    async def get_by_id(self, group_id: int) -> Group | None:
        row = await _fetch_one(
            self.db, "SELECT id, name, created_at FROM groups WHERE id = ?", (group_id,)
        )
        return Group(id=row["id"], name=row["name"], created_at=row["created_at"]) if row else None

    async def create(self, name: str) -> Group:
        created_at = _now()
        group_id = await _insert(
            self.db, "INSERT INTO groups (name, created_at) VALUES (?, ?)", (name, created_at)
        )
        return Group(id=group_id, name=name, created_at=created_at)

    async def rename(self, group_id: int, name: str) -> int:
        return await _execute(self.db, "UPDATE groups SET name = ? WHERE id = ?", (name, group_id))

    async def delete(self, group_id: int) -> int:
        return await _execute(self.db, "DELETE FROM groups WHERE id = ?", (group_id,))


class UserRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def get(self, telegram_id: int) -> User | None:
        row = await _fetch_one(self.db, "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        return self._user(row) if row else None

    async def upsert(
        self,
        telegram_id: int,
        username: str | None,
        full_name: str,
        *,
        is_root_admin: bool,
        default_reminder_time: str,
    ) -> User:
        """Регистрирует пользователя или обновляет имя/логин.

        Главный администратор (ADMIN_ID) при каждом /start получает роль admin,
        у остальных роль не меняется. Группа и настройки напоминаний сохраняются.
        """
        role = ROLE_ADMIN if is_root_admin else ROLE_STUDENT
        async with self.db.connect() as conn:
            await conn.execute(
                """
                INSERT INTO users (telegram_id, username, full_name, role,
                                   reminders_enabled, reminder_time, registered_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT (telegram_id) DO UPDATE SET
                    username  = excluded.username,
                    full_name = excluded.full_name,
                    role      = CASE WHEN excluded.role = 'admin' THEN 'admin' ELSE users.role END
                """,
                (telegram_id, username, full_name, role, default_reminder_time, _now()),
            )
            await conn.commit()
        return await self._require(telegram_id)

    async def set_group(self, telegram_id: int, group_id: int | None) -> User:
        await _execute(
            self.db, "UPDATE users SET group_id = ? WHERE telegram_id = ?", (group_id, telegram_id)
        )
        return await self._require(telegram_id)

    async def set_reminders_enabled(self, telegram_id: int, enabled: bool) -> User:
        await _execute(
            self.db,
            "UPDATE users SET reminders_enabled = ? WHERE telegram_id = ?",
            (int(enabled), telegram_id),
        )
        return await self._require(telegram_id)

    async def set_reminder_time(self, telegram_id: int, reminder_time: str) -> User:
        await _execute(
            self.db,
            "UPDATE users SET reminder_time = ? WHERE telegram_id = ?",
            (reminder_time, telegram_id),
        )
        return await self._require(telegram_id)

    async def set_role(self, telegram_id: int, role: str) -> User:
        await _execute(
            self.db, "UPDATE users SET role = ? WHERE telegram_id = ?", (role, telegram_id)
        )
        return await self._require(telegram_id)

    async def with_reminders(self) -> list[User]:
        """Все, кому нужно утреннее напоминание."""
        rows = await _fetch_all(
            self.db,
            "SELECT * FROM users WHERE reminders_enabled = 1 ORDER BY telegram_id",
        )
        return [self._user(row) for row in rows]

    async def _require(self, telegram_id: int) -> User:
        """Перечитывает только что записанную строку пользователя."""
        user = await self.get(telegram_id)
        if user is None:
            raise RuntimeError(f"пользователь {telegram_id} не найден в БД после записи")
        return user

    @staticmethod
    def _user(row: aiosqlite.Row) -> User:
        return User(
            telegram_id=row["telegram_id"],
            username=row["username"],
            full_name=row["full_name"],
            role=row["role"],
            group_id=row["group_id"],
            reminders_enabled=bool(row["reminders_enabled"]),
            reminder_time=row["reminder_time"],
            registered_at=row["registered_at"],
        )


class LessonRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def get(self, lesson_id: int) -> Lesson | None:
        row = await _fetch_one(self.db, "SELECT * FROM lessons WHERE id = ?", (lesson_id,))
        return self._lesson(row) if row else None

    async def list_for_day(self, group_id: int, weekday: int, week_number: int) -> list[Lesson]:
        """Пары дня: заданные на эту неделю и на обе недели (week_number IS NULL)."""
        rows = await _fetch_all(
            self.db,
            """
            SELECT * FROM lessons
            WHERE group_id = ? AND weekday = ? AND (week_number IS NULL OR week_number = ?)
            ORDER BY pair_number, week_number
            """,
            (group_id, weekday, week_number),
        )
        return [self._lesson(row) for row in rows]

    async def list_for_group(self, group_id: int) -> list[Lesson]:
        """Все пары группы по порядку: день, неделя (сначала «обе»), номер пары."""
        rows = await _fetch_all(
            self.db,
            """
            SELECT * FROM lessons
            WHERE group_id = ?
            ORDER BY weekday, (week_number IS NOT NULL), week_number, pair_number
            """,
            (group_id,),
        )
        return [self._lesson(row) for row in rows]

    async def add(
        self,
        group_id: int,
        *,
        weekday: int,
        week_number: int | None,
        pair_number: int,
        subject: str,
        lesson_type: str | None = None,
        room: str | None = None,
        teacher: str | None = None,
    ) -> Lesson:
        lesson_id = await _insert(
            self.db,
            """
            INSERT INTO lessons (group_id, weekday, week_number, pair_number,
                                 subject, lesson_type, room, teacher)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (group_id, weekday, week_number, pair_number, subject, lesson_type, room, teacher),
        )
        return Lesson(
            id=lesson_id,
            group_id=group_id,
            weekday=weekday,
            week_number=week_number,
            pair_number=pair_number,
            subject=subject,
            lesson_type=lesson_type,
            room=room,
            teacher=teacher,
        )

    async def update(self, lesson_id: int, **fields: Any) -> Lesson | None:
        """Изменяет переданные поля пары. None — если пара уже удалена."""
        unknown = set(fields) - set(LESSON_FIELDS)
        if unknown:
            raise ValueError(f"неизвестные поля пары: {sorted(unknown)}")
        if fields:
            assignments = ", ".join(f"{name} = ?" for name in fields)
            await _execute(
                self.db,
                f"UPDATE lessons SET {assignments} WHERE id = ?",
                (*fields.values(), lesson_id),
            )
        return await self.get(lesson_id)

    async def delete(self, lesson_id: int) -> int:
        return await _execute(self.db, "DELETE FROM lessons WHERE id = ?", (lesson_id,))

    async def count(self, group_id: int) -> int:
        row = await _fetch_one(
            self.db, "SELECT COUNT(*) AS n FROM lessons WHERE group_id = ?", (group_id,)
        )
        return row["n"] if row else 0

    @staticmethod
    def _lesson(row: aiosqlite.Row) -> Lesson:
        return Lesson(
            id=row["id"],
            group_id=row["group_id"],
            weekday=row["weekday"],
            week_number=row["week_number"],
            pair_number=row["pair_number"],
            subject=row["subject"],
            lesson_type=row["lesson_type"],
            room=row["room"],
            teacher=row["teacher"],
        )


class HomeworkRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def get(self, homework_id: int) -> Homework | None:
        row = await _fetch_one(self.db, "SELECT * FROM homework WHERE id = ?", (homework_id,))
        return self._homework(row) if row else None

    async def list_active(self, group_id: int) -> list[Homework]:
        """Невыполненные задания группы по возрастанию срока (просроченные — первыми)."""
        rows = await _fetch_all(
            self.db,
            """
            SELECT * FROM homework
            WHERE group_id = ? AND is_done = 0
            ORDER BY due_date, id
            """,
            (group_id,),
        )
        return [self._homework(row) for row in rows]

    async def list_active_due(self, group_id: int, first: date, last: date) -> list[Homework]:
        """Невыполненные задания группы со сроком в диапазоне дат включительно."""
        rows = await _fetch_all(
            self.db,
            """
            SELECT * FROM homework
            WHERE group_id = ? AND is_done = 0 AND due_date BETWEEN ? AND ?
            ORDER BY due_date, id
            """,
            (group_id, first.isoformat(), last.isoformat()),
        )
        return [self._homework(row) for row in rows]

    async def add(
        self,
        group_id: int,
        subject: str,
        description: str,
        due_date: date,
        created_by: int | None,
    ) -> Homework:
        created_at = _now()
        homework_id = await _insert(
            self.db,
            """
            INSERT INTO homework (group_id, subject, description, due_date, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (group_id, subject, description, due_date.isoformat(), created_by, created_at),
        )
        return Homework(
            id=homework_id,
            group_id=group_id,
            subject=subject,
            description=description,
            due_date=due_date,
            created_by=created_by,
            created_at=created_at,
            is_done=False,
            done_at=None,
        )

    async def mark_done(self, homework_id: int) -> Homework | None:
        """Отмечает задание выполненным. None — если оно уже удалено."""
        await _execute(
            self.db,
            "UPDATE homework SET is_done = 1, done_at = ? WHERE id = ?",
            (_now(), homework_id),
        )
        return await self.get(homework_id)

    async def delete(self, homework_id: int) -> int:
        return await _execute(self.db, "DELETE FROM homework WHERE id = ?", (homework_id,))

    async def count(self, group_id: int) -> int:
        row = await _fetch_one(
            self.db, "SELECT COUNT(*) AS n FROM homework WHERE group_id = ?", (group_id,)
        )
        return row["n"] if row else 0

    @staticmethod
    def _homework(row: aiosqlite.Row) -> Homework:
        return Homework(
            id=row["id"],
            group_id=row["group_id"],
            subject=row["subject"],
            description=row["description"],
            due_date=date.fromisoformat(row["due_date"]),
            created_by=row["created_by"],
            created_at=row["created_at"],
            is_done=bool(row["is_done"]),
            done_at=row["done_at"],
        )
