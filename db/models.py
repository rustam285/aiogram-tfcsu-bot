"""Модели строк БД — с ними работают репозитории, сервисы и хендлеры."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Значения users.role, совпадающие с CHECK в схеме БД
ROLE_STUDENT = "student"
ROLE_ADMIN = "admin"


@dataclass(frozen=True)
class Group:
    """Учебная группа; created_at — UTC в ISO 8601."""

    id: int
    name: str
    created_at: str


@dataclass(frozen=True)
class User:
    """Зарегистрированный пользователь: роль, группа и настройки напоминаний."""

    telegram_id: int
    username: str | None
    full_name: str
    role: str
    group_id: int | None
    reminders_enabled: bool
    reminder_time: str  # «ЧЧ:ММ»
    registered_at: str

    @property
    def is_admin(self) -> bool:
        """True — роль admin (ROLE_ADMIN); иначе студент."""
        return self.role == ROLE_ADMIN

    @property
    def first_name(self) -> str:
        """Первое слово полного имени; пустая строка, если full_name пуст."""
        return self.full_name.split(" ", 1)[0] if self.full_name else ""


@dataclass(frozen=True)
class Lesson:
    """Пара расписания; время берётся из PAIR_TIMES по pair_number и в БД не хранится."""

    id: int
    group_id: int
    weekday: int  # 1 = пн … 7 = вс
    week_number: int | None  # 1 / 2 / None = обе недели
    pair_number: int  # 1–8
    subject: str
    lesson_type: str | None
    room: str | None
    teacher: str | None


@dataclass(frozen=True)
class Homework:
    """Домашнее задание группы: срок как date и отметка выполнения."""

    id: int
    group_id: int
    subject: str
    description: str
    due_date: date
    created_by: int | None  # telegram_id автора; None — у демо-заданий или если автор удалён (SET NULL)
    created_at: str
    is_done: bool
    done_at: str | None
