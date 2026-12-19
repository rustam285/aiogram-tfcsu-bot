"""Inline-клавиатуры: выбор группы, календарь, настройки, панель администратора."""

from __future__ import annotations

from calendar import monthrange
from datetime import date

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.models import Group, Lesson, User
from keyboards.callbacks import Cb
from services.schedule import PAIR_TIMES, WEEKDAY_SHORT

MONTHS = (
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
)

_BUTTON_TEXT_LIMIT = 60  # лимит Telegram — 64 символа

_Row = list[tuple[str, str]]


def _kb(rows: list[_Row]) -> InlineKeyboardMarkup:
    """Клавиатура из строк вида [(текст кнопки, callback_data), …]."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=data) for text, data in row]
            for row in rows
        ]
    )


def _clip(text: str) -> str:
    return text if len(text) <= _BUTTON_TEXT_LIMIT else text[: _BUTTON_TEXT_LIMIT - 1] + "…"


def cancel_kb() -> InlineKeyboardMarkup:
    return _kb([[("❌ Отмена", Cb.CANCEL)]])


# -- группы -------------------------------------------------------------------------


def lesson_label(lesson: Lesson) -> str:
    """Подпись кнопки пары в списке: «пн · 1-я нед. · 3 пара · Интернет-технологии»."""
    week = "обе" if lesson.week_number is None else f"{lesson.week_number}-я"
    return _clip(
        f"{WEEKDAY_SHORT[lesson.weekday]} · {week} нед. · {lesson.pair_number} пара · {lesson.subject}"
    )


def groups_kb(groups: list[Group]) -> InlineKeyboardMarkup:
    """Выбор своей группы студентом."""
    buttons = [(group.name, f"{Cb.GROUP_PICK}{group.id}") for group in groups]
    return _kb([buttons[start : start + 2] for start in range(0, len(buttons), 2)])


# -- календарь /date: год → месяц → день ---------------------------------------------


def years_kb(today: date) -> InlineKeyboardMarkup:
    """Текущий и следующий год: учебный год переходит через 1 января."""
    return _kb([[(str(year), f"{Cb.YEAR}{year}") for year in (today.year, today.year + 1)]])


def months_kb(year: int) -> InlineKeyboardMarkup:
    rows = [
        [(MONTHS[number - 1], f"{Cb.MONTH}{year}_{number}") for number in range(start, start + 4)]
        for start in (1, 5, 9)
    ]
    return _kb([*rows, [("◀️ Назад", Cb.DATE_HOME)]])


def days_kb(year: int, month: int, today: date) -> InlineKeyboardMarkup:
    """Сетка дней, выровненная по дням недели; сегодняшний день — в скобках."""
    empty: tuple[str, str] = ("·", Cb.DATE_NOOP)
    row: _Row = [empty] * (date(year, month, 1).isoweekday() - 1)
    rows: list[_Row] = []
    for day in range(1, monthrange(year, month)[1] + 1):
        label = f"[{day}]" if date(year, month, day) == today else str(day)
        row.append((label, f"{Cb.DAY}{year}_{month}_{day}"))
        if len(row) == 7:
            rows.append(row)
            row = []
    rows.append(row + [empty] * (7 - len(row)))
    rows.append([("◀️ Назад", f"{Cb.YEAR}{year}")])
    return _kb(rows)


# -- настройки ----------------------------------------------------------------------


def settings_kb(user: User) -> InlineKeyboardMarkup:
    toggle = "🔕 Выключить напоминания" if user.reminders_enabled else "🔔 Включить напоминания"
    return _kb(
        [
            [("👥 Сменить группу", Cb.SETTINGS_GROUP)],
            [(toggle, Cb.SETTINGS_TOGGLE)],
            [("⏰ Изменить время напоминания", Cb.SETTINGS_TIME)],
        ]
    )


# -- панель администратора ----------------------------------------------------------


def admin_menu_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [("👥 Группы", Cb.ADMIN_GROUPS)],
            [("📅 Расписание", Cb.ADMIN_LESSONS)],
            [("🔑 Роли", Cb.ADMIN_ROLES)],
        ]
    )


def confirm_kb(confirm_text: str, confirm_data: str, back_data: str) -> InlineKeyboardMarkup:
    """Подтверждение опасного действия: [подтвердить] / [назад]."""
    return _kb([[(confirm_text, confirm_data)], [("◀️ Назад", back_data)]])


def roles_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [("✅ Выдать роль", Cb.ROLE_GRANT)],
            [("❌ Снять роль", Cb.ROLE_REVOKE)],
            [("◀️ Назад", Cb.ADMIN_MENU)],
        ]
    )


def groups_admin_kb(groups: list[Group]) -> InlineKeyboardMarkup:
    """Каждая группа — строка: название (открывает её пары), переименовать, удалить."""
    rows = [
        [
            (group.name, f"{Cb.LESSONS_OF_GROUP}{group.id}"),
            ("✏️", f"{Cb.GROUP_RENAME}{group.id}"),
            ("🗑", f"{Cb.GROUP_ASK_DELETE}{group.id}"),
        ]
        for group in groups
    ]
    return _kb([*rows, [("➕ Добавить группу", Cb.GROUP_ADD)], [("◀️ Назад", Cb.ADMIN_MENU)]])


def choose_group_kb(groups: list[Group]) -> InlineKeyboardMarkup:
    """Выбор группы в разделе «Расписание»."""
    rows = [[(group.name, f"{Cb.LESSONS_OF_GROUP}{group.id}")] for group in groups]
    return _kb([*rows, [("◀️ Назад", Cb.ADMIN_MENU)]])


def lessons_kb(group_id: int, lessons: list[Lesson]) -> InlineKeyboardMarkup:
    rows = [[(lesson_label(lesson), f"{Cb.LESSON_OPEN}{lesson.id}")] for lesson in lessons]
    return _kb(
        [*rows, [("➕ Добавить пару", f"{Cb.LESSON_ADD}{group_id}")], [("◀️ Назад", Cb.ADMIN_LESSONS)]]
    )


def lesson_card_kb(lesson: Lesson) -> InlineKeyboardMarkup:
    """Карточка пары: кнопки редактирования каждого поля, удаление, возврат к списку."""

    def field(name: str) -> str:
        return f"{Cb.LESSON_FIELD}{lesson.id}:{name}"

    return _kb(
        [
            [("📅 День", field("weekday")), ("🗓 Неделя", field("week_number")), ("🔢 Пара", field("pair_number"))],
            [("📖 Предмет", field("subject")), ("🏷 Тип", field("lesson_type")), ("🚪 Аудитория", field("room"))],
            [("👤 Преподаватель", field("teacher"))],
            [("❌ Удалить пару", f"{Cb.LESSON_ASK_DELETE}{lesson.id}")],
            [("◀️ К списку пар", f"{Cb.LESSONS_OF_GROUP}{lesson.group_id}")],
        ]
    )


# -- шаги диалога пары --------------------------------------------------------------


def weekday_kb() -> InlineKeyboardMarkup:
    rows = [
        [(WEEKDAY_SHORT[day].capitalize(), f"{Cb.LESSON_WEEKDAY}{day}") for day in days]
        for days in (range(1, 5), range(5, 8))
    ]
    return _kb([*rows, [("❌ Отмена", Cb.CANCEL)]])


def week_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [("1-я неделя (нечётная)", f"{Cb.LESSON_WEEK}1"), ("2-я неделя (чётная)", f"{Cb.LESSON_WEEK}2")],
            [("Обе недели", f"{Cb.LESSON_WEEK}0")],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def pair_kb() -> InlineKeyboardMarkup:
    """Номера пар с временем начала — по 4 в строке."""
    buttons = [(f"{number} · {time[:5]}", f"{Cb.LESSON_PAIR}{number}") for number, time in PAIR_TIMES.items()]
    return _kb(
        [
            buttons[0:4],
            buttons[4:8],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def lesson_type_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [("Лекция", f"{Cb.LESSON_TYPE}лекция"), ("ПЗ", f"{Cb.LESSON_TYPE}пз"), ("ЛБ", f"{Cb.LESSON_TYPE}лб")],
            [("Пропустить ▸", f"{Cb.LESSON_TYPE}-")],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def skip_kb() -> InlineKeyboardMarkup:
    """Для необязательных текстовых шагов."""
    return _kb([[("Пропустить ▸", Cb.LESSON_SKIP)], [("❌ Отмена", Cb.CANCEL)]])
