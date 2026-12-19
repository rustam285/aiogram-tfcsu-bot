"""Точка входа main.run(): старт (меню команд, напоминания, polling) и корректная остановка.

Сеть подменена сессией «fake Telegram» — токен не нужен.
"""

from __future__ import annotations

import asyncio

import main as entry_point
from aiogram.methods import DeleteWebhook, GetUpdates, SetMyCommands
from aiogram.test import BotTestEnvironment

from bot_helpers import get_dispatcher, make_blueprint
from conftest import ADMIN_ID, run_async


def forget(observer, callback) -> None:
    """Снимает обработчик события: диспетчер общий на весь прогон тестов."""
    observer.handlers[:] = [handler for handler in observer.handlers if handler.callback is not callback]


def test_run_starts_polling_reminders_and_stops_cleanly(services, settings, monkeypatch) -> None:
    async def scenario() -> None:
        dispatcher = get_dispatcher(services)
        environment = BotTestEnvironment(
            blueprint=make_blueprint(), dispatcher=dispatcher, default_wait_timeout=1.0
        )
        started, stopped = asyncio.Event(), asyncio.Event()

        async def on_startup(**kwargs) -> None:
            started.set()

        async def on_shutdown(**kwargs) -> None:
            stopped.set()

        dispatcher.startup.register(on_startup)
        dispatcher.shutdown.register(on_shutdown)

        created = []
        real_create_services = entry_point.create_services

        def spy_create_services(*args, **kwargs):
            created.append(real_create_services(*args, **kwargs))
            return created[-1]

        # run() сама создаёт Bot, сервисы и диспетчер — подменяем их фейковыми
        monkeypatch.setattr(entry_point, "Bot", lambda token: environment.bot)
        monkeypatch.setattr(entry_point, "create_dispatcher", get_dispatcher)
        monkeypatch.setattr(entry_point, "create_services", spy_create_services)

        # Настоящий getUpdates — длинный опрос, он ждёт ответа сервера; fake отвечает мгновенно,
        # и цикл опроса монополизировал бы event loop. Добавляем ожидание только для него.
        real_make_request = environment.session.make_request

        async def yielding_make_request(bot, method, timeout=None):
            if isinstance(method, GetUpdates):
                await asyncio.sleep(0.01)
            return await real_make_request(bot, method, timeout)

        monkeypatch.setattr(environment.session, "make_request", yielding_make_request)

        task = asyncio.create_task(entry_point.run(settings))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            for _ in range(300):  # ждём первый опрос Telegram
                if environment.calls.count(GetUpdates):
                    break
                await asyncio.sleep(0.01)

            menus = environment.calls.all(SetMyCommands)
            user_commands = [command.command for command in menus[0].commands]
            admin_commands = [command.command for command in menus[1].commands]
            assert user_commands[:3] == ["start", "today", "tomorrow"] and "admin" not in user_commands
            assert "admin" in admin_commands and menus[1].scope.chat_id == ADMIN_ID
            assert environment.calls.count(DeleteWebhook) == 1  # режим long polling
            assert environment.calls.count(GetUpdates) > 0  # опрос Telegram идёт
            assert created[0].reminders.scheduler.running  # планировщик напоминаний запущен
        finally:
            await dispatcher.stop_polling()
            await asyncio.wait_for(task, timeout=5)
            session_closed = environment.session.closed  # dispose() закрыл бы сессию сам
            forget(dispatcher.startup, on_startup)
            forget(dispatcher.shutdown, on_shutdown)
            await environment.dispose()

        assert stopped.is_set()
        assert session_closed  # сессия с Telegram закрыта самой программой
        assert not created[0].reminders.scheduler.running  # планировщик остановлен до выхода

    run_async(scenario())
