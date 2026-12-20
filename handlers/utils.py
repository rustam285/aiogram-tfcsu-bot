"""Помощники хендлеров: ответы пользователю, начало FSM-диалога, выбор группы."""

from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from keyboards.inline import groups_kb
from services import Services
from services.texts import split_message

NOT_REGISTERED = "Вы ещё не зарегистрированы. Нажмите /start — и начнём."
NO_GROUPS = "В базе пока нет ни одной группы. Обратитесь к администратору бота."
NO_RIGHTS = "⛔ Эта функция только для администратора."
CHOOSE_GROUP = "Выберите свою группу:"

# События, с которыми работают хендлеры и фильтры: бот принимает только личные сообщения.
Event = Message | CallbackQuery


def chat_id(event: Event) -> int:
    """Личный чат: его id совпадает с id пользователя."""
    return event.chat.id if isinstance(event, Message) else event.from_user.id


async def answer_long(event: Event, text: str) -> None:
    """Отправляет текст; длинный (например, расписание за неделю) разбивается на части."""
    for part in split_message(text):
        await event.bot.send_message(chat_id(event), part)


async def respond(event: Event, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """Кнопке — редактирует сообщение с меню, обычному сообщению — отвечает новым."""
    if isinstance(event, CallbackQuery):
        target = event.message
        if isinstance(target, Message):
            try:
                await target.edit_text(text, reply_markup=reply_markup)
                return
            except TelegramBadRequest as e:
                # Telegram отклоняет правку при совпадении содержимого («message is not modified»):
                # повторное нажатие той же кнопки — не ошибка, оставляем сообщение как есть.
                if "message is not modified" in (e.message or "").lower():
                    return
    await event.bot.send_message(chat_id(event), text, reply_markup=reply_markup)


async def notify(event: Event, text: str) -> None:
    """Короткое замечание: всплывающее окно для кнопки, обычный ответ для сообщения."""
    if isinstance(event, CallbackQuery):
        await event.answer(text, show_alert=True)
    else:
        await event.answer(text)


async def start_dialog(state: FSMContext, first: State, **data: object) -> None:
    """Начинает FSM-диалог: очищает данные предыдущего диалога и устанавливает первый шаг."""
    await state.set_data(data)
    await state.set_state(first)


async def show_group_choice(event: Event, svc: Services) -> None:
    """Предлагает выбрать группу из списка (или сообщает, что групп пока нет)."""
    if isinstance(event, CallbackQuery):
        await event.answer()  # снимаем «часики» с кнопки
    groups = await svc.schedule.groups.get_all()
    if not groups:
        return await respond(event, NO_GROUPS)
    await respond(event, CHOOSE_GROUP, groups_kb(groups))
