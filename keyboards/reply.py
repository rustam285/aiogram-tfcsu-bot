"""Reply-клавиатура главного меню — те же действия, что и команды."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


class Btn:
    """Тексты кнопок главного меню."""

    TODAY = "📅 Сегодня"
    TOMORROW = "🔜 Завтра"
    WEEK = "🗓 Неделя"
    DATE = "📆 На дату"
    HW = "📚 ДЗ"
    HW_ADD = "➕ Добавить ДЗ"
    DEADLINES = "⏰ Дедлайны"
    SETTINGS = "⚙️ Настройки"
    ADMIN = "🛠 Админ-панель"


MENU_TEXTS = frozenset(
    {
        Btn.TODAY,
        Btn.TOMORROW,
        Btn.WEEK,
        Btn.DATE,
        Btn.HW,
        Btn.HW_ADD,
        Btn.DEADLINES,
        Btn.SETTINGS,
        Btn.ADMIN,
    }
)


def main_menu(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [Btn.TODAY, Btn.TOMORROW],
        [Btn.WEEK, Btn.DATE],
        [Btn.HW, Btn.HW_ADD],
        [Btn.DEADLINES, Btn.SETTINGS],
    ]
    if is_admin:
        rows.append([Btn.ADMIN])
    keyboard = [[KeyboardButton(text=text) for text in row] for row in rows]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)
