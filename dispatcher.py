"""Сборка диспетчера: middlewares и порядок подключения роутеров.

Порядок важен:
1. common.system_router — /help и /cancel (работают на любом шаге диалога);
2. admin, homework, student — команды, FSM-шаги и кнопки;
3. common.router — /start и fallback для неправильных команд. Он подключается ПОСЛЕДНИМ,
   поэтому срабатывает, только если обновление не подошло ни одному хендлеру выше (README, раздел 7, п. 23).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import ExceptionTypeFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ErrorEvent, Message, Update

from handlers import admin, common, homework, student
from handlers.guards import GroupNotSelected, NotRegistered
from handlers.utils import notify, show_group_choice
from keyboards.reply import MENU_TEXTS
from services import Services
from services.exceptions import BotError

logger = logging.getLogger(__name__)

_Handler = Callable[..., Awaitable[Any]]


def interrupts_dialog(text: str) -> bool:
    """Команда или кнопка меню прерывает диалог; /help и /cancel обрабатываются сами."""
    if text.split("@", 1)[0] in ("/help", "/cancel"):
        return False
    return text.startswith("/") or text in MENU_TEXTS


async def cancel_dialog_on_command(handler: _Handler, event: Update, data: dict[str, Any]) -> Any:
    """Любая команда (кроме /help и /cancel) прерывает FSM-диалог и сразу выполняется."""
    message = event.message
    context: FSMContext | None = data.get("state")
    if (
        message is not None
        and message.text
        and interrupts_dialog(message.text)
        and context is not None
        and data.get("raw_state") is not None
    ):
        await context.clear()
        data["raw_state"] = None  # сброс виден фильтрам в этом же обновлении: сработает StateFilter(None)
    return await handler(event, data)


async def load_user(handler: _Handler, event: Message | CallbackQuery, data: dict[str, Any]) -> Any:
    """Кладёт пользователя из БД в data["user"] (None — ещё не нажимал /start) и пишет строку лога."""
    services: Services = data["svc"]
    sender = event.from_user
    data["user"] = await services.users.get(sender.id) if sender is not None else None
    if isinstance(event, Message):
        logger.info("Сообщение от %s: %s", sender.id if sender else "?", (event.text or event.content_type)[:80])
    else:
        logger.info("Кнопка от %s: %s", sender.id if sender else "?", event.data)
    return await handler(event, data)


async def on_access_error(event: ErrorEvent, svc: Services) -> None:
    """Нет регистрации или группы (NotRegistered / GroupNotSelected): подсказка вместо ответа.

    Фильтры Registered / WithGroup сообщают об отказе исключением, а не возвратом False —
    иначе обновление дошло бы до fallback и пользователь получил бы два ответа.
    Ответивший обработчик (вернувший не UNHANDLED) считается справившимся, до fallback не доходит.
    """
    update = event.update
    target = update.message or update.callback_query
    if isinstance(event.exception, GroupNotSelected):
        await show_group_choice(target, svc)
    else:
        await notify(target, str(event.exception))


async def on_bot_error(event: ErrorEvent) -> None:
    """Ожидаемые ошибки (неверный id, нет прав, прошлое в сроке…): текст — пользователю, без трейсбека.

    Состояние диалога не меняется, поэтому бот продолжает ждать корректный ввод.
    """
    update = event.update
    text = f"⚠️ {event.exception}"
    if update.callback_query is not None:
        await update.callback_query.answer(text, show_alert=True)
    elif update.message is not None:
        await update.message.answer(text)


async def on_unexpected_error(event: ErrorEvent, bot: Bot) -> None:
    """Любая другая ошибка: трейсбек — в лог, пользователю — извинение. Бот продолжает работу."""
    logger.exception("Ошибка при обработке обновления", exc_info=event.exception)
    update = event.update
    try:
        if update.callback_query is not None:
            await update.callback_query.answer("Произошла ошибка. Попробуйте ещё раз.", show_alert=True)
        elif update.message is not None:
            await update.message.answer(
                "😔 Что-то пошло не так. Ошибка записана в лог — попробуйте ещё раз или нажмите /start."
            )
    except TelegramAPIError:
        pass  # пользователь недоступен — остаётся запись в логе


def create_dispatcher(services: Services) -> Dispatcher:
    """Собирает диспетчер: middlewares, порядок роутеров, обработчики ошибок.

    FSM-хранилище — MemoryStorage (по умолчанию): после перезапуска бота диалоги сбрасываются,
    пользователь, прерванный посреди диалога, начинает его заново.
    """
    dp = Dispatcher()
    # Сервисы кладутся в данные диспетчера, а не в замыкание, чтобы тесты могли подменить svc:
    # Router нельзя подключить к двум Dispatcher, поэтому диспетчер собирается один на весь прогон.
    dp["svc"] = services
    dp.update.outer_middleware(cancel_dialog_on_command)
    dp.message.outer_middleware(load_user)
    dp.callback_query.outer_middleware(load_user)
    dp.message.filter(F.chat.type == ChatType.PRIVATE)  # бот работает в личных сообщениях
    dp.include_routers(
        common.system_router, admin.router, homework.router, student.router, common.router
    )
    # Обработчики ошибок — от частных к общим: исключение получает первый подходящий
    # по ExceptionTypeFilter, а ответивший (вернувший не UNHANDLED) останавливает поиск.
    dp.errors.register(on_access_error, ExceptionTypeFilter(NotRegistered, GroupNotSelected))
    dp.errors.register(on_bot_error, ExceptionTypeFilter(BotError))
    dp.errors.register(on_unexpected_error)
    return dp
