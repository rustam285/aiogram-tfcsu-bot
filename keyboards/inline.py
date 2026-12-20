"""Inline-клавиатуры: выбор группы, календарь, настройки, панель администратора.

Здесь же клавиатуры шагов диалога пары (день, неделя, номер и тип пары), «Пропустить»
для необязательных шагов и экран подтверждения удаления (confirm_kb).
"""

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

# 60 — ограничение проекта: документированного лимита на длину text у InlineKeyboardButton
# в Bot API нет (1–64 байта — лимит callback_data, не text).
_BUTTON_TEXT_LIMIT = 60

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
    """Обрезает текст кнопки до лимита: 59 символов плюс многоточие «…»."""
    return text if len(text) <= _BUTTON_TEXT_LIMIT else text[: _BUTTON_TEXT_LIMIT - 1] + "…"


def cancel_kb() -> InlineKeyboardMarkup:
    """Кнопка «❌ Отмена» (Cb.CANCEL): обрабатывается как /cancel — сброс диалога."""
    return _kb([[("❌ Отмена", Cb.CANCEL)]])


# -- группы -------------------------------------------------------------------------


def lesson_label(lesson: Lesson) -> str:
    """Подпись кнопки пары в списке: «пн · 1-я нед. · 3 пара · Интернет-технологии».

    Предмет — последним: _clip откусывает хвост, поэтому при обрезке пострадает название,
    а не день и номер пары.
    """
    week = "обе" if lesson.week_number is None else f"{lesson.week_number}-я"
    return _clip(
        f"{WEEKDAY_SHORT[lesson.weekday]} · {week} нед. · {lesson.pair_number} пара · {lesson.subject}"
    )


def groups_kb(groups: list[Group]) -> InlineKeyboardMarkup:
    """Выбор своей группы студентом (после /start или в /settings): две кнопки в строке."""
    buttons = [(group.name, f"{Cb.GROUP_PICK}{group.id}") for group in groups]
    return _kb([buttons[start : start + 2] for start in range(0, len(buttons), 2)])


# -- календарь /date: год → месяц → день ---------------------------------------------


def years_kb(today: date) -> InlineKeyboardMarkup:
    """Текущий и следующий год: учебный год переходит через 1 января."""
    return _kb([[(str(year), f"{Cb.YEAR}{year}") for year in (today.year, today.year + 1)]])


def months_kb(year: int) -> InlineKeyboardMarkup:
    """12 месяцев года по четыре в строке плюс «◀️ Назад» к выбору года."""
    rows = [
        [(MONTHS[number - 1], f"{Cb.MONTH}{year}_{number}") for number in range(start, start + 4)]
        for start in (1, 5, 9)
    ]
    return _kb([*rows, [("◀️ Назад", Cb.DATE_HOME)]])


def days_kb(year: int, month: int, today: date) -> InlineKeyboardMarkup:
    """Сетка дней месяца, выровненная по дням недели; сегодняшний день — в скобках.

    Пустые клетки — кнопки DATE_NOOP, нажатие на них только снимает «часики». Кнопки дней
    FSM не трогают: нажатие даже на день старого календаря показывает расписание и не
    прерывает диалог («грабли» п. 14); исключение — «◀️ Назад» из месяцев: cal_home
    сбрасывает FSM.
    """
    # Неделя начинается с понедельника, isoweekday даёт пн=1: минус единица — число пустых
    # клеток перед 1-м числом.
    empty: tuple[str, str] = ("·", Cb.DATE_NOOP)
    row: _Row = [empty] * (date(year, month, 1).isoweekday() - 1)
    rows: list[_Row] = []
    for day in range(1, monthrange(year, month)[1] + 1):  # monthrange()[1] — число дней в месяце
        label = f"[{day}]" if date(year, month, day) == today else str(day)
        row.append((label, f"{Cb.DAY}{year}_{month}_{day}"))
        if len(row) == 7:
            rows.append(row)
            row = []
    rows.append(row + [empty] * (7 - len(row)))  # последнюю строку дополняем до 7 клеток
    # «Назад» шлёт callback года — cal_year показывает месяцы того же года.
    rows.append([("◀️ Назад", f"{Cb.YEAR}{year}")])
    return _kb(rows)


# -- настройки ----------------------------------------------------------------------


def settings_kb(user: User) -> InlineKeyboardMarkup:
    """Клавиатура /settings: подпись переключателя зависит от текущего состояния напоминаний."""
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
    """Главное меню администратора: группы, расписание, роли."""
    return _kb(
        [
            [("👥 Группы", Cb.ADMIN_GROUPS)],
            [("📅 Расписание", Cb.ADMIN_LESSONS)],
            [("🔑 Роли", Cb.ADMIN_ROLES)],
        ]
    )


def confirm_kb(confirm_text: str, confirm_data: str, back_data: str) -> InlineKeyboardMarkup:
    """Подтверждение опасного действия: [подтвердить] / [назад].

    Удаление группы и пары — в два нажатия: confirm_data ведёт на callback фактического
    удаления, back_data возвращает к списку.
    """
    return _kb([[(confirm_text, confirm_data)], [("◀️ Назад", back_data)]])


def roles_kb() -> InlineKeyboardMarkup:
    """Действия с ролью: выдать или снять; «назад» возвращает в меню администратора."""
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
    """Список пар группы: каждая пара — кнопка с подписью lesson_label, плюс добавление."""
    rows = [[(lesson_label(lesson), f"{Cb.LESSON_OPEN}{lesson.id}")] for lesson in lessons]
    return _kb(
        [*rows, [("➕ Добавить пару", f"{Cb.LESSON_ADD}{group_id}")], [("◀️ Назад", Cb.ADMIN_LESSONS)]]
    )


def lesson_card_kb(lesson: Lesson) -> InlineKeyboardMarkup:
    """Карточка пары: кнопки редактирования каждого поля, удаление, возврат к списку.

    Кнопка могла остаться от уже удалённой пары: существование проверяет обработчик через
    сервис (NotFoundError — подкласс BotError), пользователь получит готовый текст, а не
    трейсбек («грабли» п. 15).
    """

    def field(name: str) -> str:
        """Callback редактирования поля: lsn:fld:<id пары>:<имя поля>."""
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
    """Дни недели в две строки: пн–чт и пт–вс; кнопка шлёт номер дня 1–7 (пн=1)."""
    rows = [
        [(WEEKDAY_SHORT[day].capitalize(), f"{Cb.LESSON_WEEKDAY}{day}") for day in days]
        for days in (range(1, 5), range(5, 8))
    ]
    return _kb([*rows, [("❌ Отмена", Cb.CANCEL)]])


def week_kb() -> InlineKeyboardMarkup:
    """Выбор чётности: lsn:wk:1, lsn:wk:2 или lsn:wk:0 («обе недели»)."""
    return _kb(
        [
            [("1-я неделя (нечётная)", f"{Cb.LESSON_WEEK}1"), ("2-я неделя (чётная)", f"{Cb.LESSON_WEEK}2")],
            [("Обе недели", f"{Cb.LESSON_WEEK}0")],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def pair_kb() -> InlineKeyboardMarkup:
    """Номера пар с временем начала — по 4 в строке.

    В PAIR_TIMES восемь пар, поэтому строки buttons[0:4] и buttons[4:8] покрывают все;
    срез time[:5] оставляет только время начала («08:00» из «08:00–09:30»).
    """
    buttons = [(f"{number} · {time[:5]}", f"{Cb.LESSON_PAIR}{number}") for number, time in PAIR_TIMES.items()]
    return _kb(
        [
            buttons[0:4],
            buttons[4:8],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def lesson_type_kb() -> InlineKeyboardMarkup:
    """Тип занятия: лекция, ПЗ или ЛБ; «Пропустить ▸» шлёт «-» — пара останется без типа."""
    return _kb(
        [
            [("Лекция", f"{Cb.LESSON_TYPE}лекция"), ("ПЗ", f"{Cb.LESSON_TYPE}пз"), ("ЛБ", f"{Cb.LESSON_TYPE}лб")],
            [("Пропустить ▸", f"{Cb.LESSON_TYPE}-")],
            [("❌ Отмена", Cb.CANCEL)],
        ]
    )


def skip_kb() -> InlineKeyboardMarkup:
    """Для необязательных текстовых шагов (аудитория, преподаватель): lsn:skip — пустое значение."""
    return _kb([[("Пропустить ▸", Cb.LESSON_SKIP)], [("❌ Отмена", Cb.CANCEL)]])
