"""Reply-клавиатура главного меню — те же действия, что и команды.

Кнопки дублируют команды и, как команды, прерывают диалог: middleware диспетчера видит
их тексты в MENU_TEXTS и сбрасывает FSM перед выполнением.
"""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


class Btn:
    """Тексты кнопок главного меню.

    Хендлеры сравнивают с ними текст сообщения (F.text == Btn.…): изменив текст здесь,
    нужно поменять и фильтры хендлеров.
    """

    TODAY = "📅 Сегодня"
    TOMORROW = "🔜 Завтра"
    WEEK = "🗓 Неделя"
    DATE = "📆 На дату"
    HW = "📚 ДЗ"
    HW_ADD = "➕ Добавить ДЗ"
    DEADLINES = "⏰ Дедлайны"
    SETTINGS = "⚙️ Настройки"
    ADMIN = "🛠 Админ-панель"


# Кнопки меню прерывают диалог, как команды: dispatcher.interrupts_dialog проверяет по этому
# набору, надо ли сбросить FSM перед выполнением.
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
    """Reply-меню после /start и выбора группы; администратору добавляется «🛠 Админ-панель»."""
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
