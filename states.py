"""Состояния FSM-диалогов (хранилище — MemoryStorage: незавершённые диалоги сбрасываются при рестарте)."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class HwForm(StatesGroup):
    """Добавление домашнего задания: предмет → описание → срок."""

    subject = State()
    description = State()
    due_date = State()


class SettingsForm(StatesGroup):
    """Изменение времени напоминания."""

    reminder_time = State()


class GroupForm(StatesGroup):
    """Добавление и переименование группы."""

    name = State()
    new_name = State()


class RoleForm(StatesGroup):
    """Выдача и снятие роли администратора по Telegram ID."""

    grant_id = State()
    revoke_id = State()


class LessonForm(StatesGroup):
    """Пара: шаги добавления; те же состояния используются при редактировании поля."""

    weekday = State()
    week = State()
    pair_number = State()
    subject = State()
    lesson_type = State()
    room = State()
    teacher = State()
