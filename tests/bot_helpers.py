"""Сценарии на «fake Telegram» (aiogram.test): настоящий Dispatcher, но без сети и токена.

Один диспетчер на весь прогон: роутеры проекта — объекты модулей, а aiogram не позволяет
подключить роутер к двум диспетчерам. Сервисы подменяются через workflow data перед каждым сценарием.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from aiogram.test import Blueprint, BotTestEnvironment, UserActor
from aiogram.types import InlineKeyboardMarkup

from conftest import ADMIN_ID, run_async
from dispatcher import Dispatcher, create_dispatcher
from services import Services
from services.exceptions import BotError

ADMIN, IVAN, MARIA = ADMIN_ID, 1001, 1002

_dispatcher: Dispatcher | None = None


def get_dispatcher(services: Services) -> Dispatcher:
    """Диспетчер проекта, собранный как в main(), с сервисами текущего теста."""
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = create_dispatcher(services)
    else:
        _dispatcher["svc"] = services
    return _dispatcher


def make_blueprint() -> Blueprint:
    """Три пользователя в личных чатах с ботом; регистрируются только те, кто нажмёт /start."""
    blueprint = Blueprint()
    for user_id, first_name in ((ADMIN, "Админ"), (IVAN, "Иван"), (MARIA, "Мария")):
        blueprint.add_private_chat(blueprint.add_user(first_name, id=user_id))
    return blueprint


def run_scenario(
    services: Services,
    scenario: Callable[[BotTestEnvironment], Awaitable[None]],
    *,
    allow_errors: bool = False,
) -> None:
    """Прогоняет сценарий; в конце проверяет, что ни один апдейт не упал с неожиданной ошибкой."""

    async def run() -> None:
        environment = BotTestEnvironment(
            blueprint=make_blueprint(), dispatcher=get_dispatcher(services), default_wait_timeout=1.0
        )
        try:
            await scenario(environment)
        finally:
            routes = list(environment.all_routes)
            await environment.dispose()
        if not allow_errors:
            failed = [
                record
                for record in routes
                if record.exception is not None and not isinstance(record.exception, BotError)
            ]
            assert not failed, "Неожиданные ошибки в хендлерах:\n" + "\n".join(
                record.describe() for record in failed
            )

    run_async(run())


def actor(environment: BotTestEnvironment, user_id: int) -> UserActor:
    return environment.user(user_id).in_(user_id)


async def register(environment: BotTestEnvironment, user_id: int, group_id: int | None) -> UserActor:
    """/start и, если группа задана, её выбор."""
    user = actor(environment, user_id)
    await user.send("/start")
    if group_id is not None:
        await user.click(f"grp:pick:{group_id}")
    return user


def bot_texts(user: UserActor) -> list[str]:
    """Тексты всех сообщений бота в чате (в их текущем, возможно отредактированном виде)."""
    return [
        message.text
        for message in user.chat.messages
        if message.from_user is not None and message.from_user.is_bot and message.text
    ]


def last_text(user: UserActor) -> str:
    return user.chat.messages[-1].text or ""


def text_with(user: UserActor, needle: str) -> str:
    """Последнее сообщение бота, содержащее needle."""
    for text in reversed(bot_texts(user)):
        if needle in text:
            return text
    return ""


def buttons(user: UserActor) -> set[str]:
    """callback_data всех inline-кнопок, которые сейчас есть в чате."""
    found: set[str] = set()
    for message in user.chat.messages:
        markup = message.reply_markup
        if isinstance(markup, InlineKeyboardMarkup):
            found.update(
                button.callback_data
                for row in markup.inline_keyboard
                for button in row
                if button.callback_data
            )
    return found


def assert_replied(user: UserActor, *needles: str) -> None:
    """Все needles встречаются хотя бы в одном сообщении бота."""
    replies = "\n\n".join(bot_texts(user))
    missing = [needle for needle in needles if needle not in replies]
    assert not missing, f"Бот не ответил: {missing}\nОтветы бота:\n{replies}"


async def pick_date(user: UserActor, year: int, month: int, day: int) -> str:
    """Выбор даты через календарь /date: год → месяц → день. Возвращает расписание на дату."""
    await user.send("/date")
    await user.click(f"year_{year}")
    await user.click(f"month_{year}_{month}")
    await user.click(f"day_{year}_{month}_{day}")
    return last_text(user)
