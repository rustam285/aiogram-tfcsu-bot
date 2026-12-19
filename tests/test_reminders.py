"""Утренние напоминания (п. 19–21 ТЗ): текст, планировщик по данным из БД, устойчивость к ошибкам.

Задания появляются в планировщике только после start(), поэтому сценарии с проверкой заданий
выполняются под работающим планировщиком (with_scheduler).
"""

from datetime import date, timedelta

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from bot_helpers import IVAN, assert_replied, register, run_scenario
from conftest import TODAY, run_async
from db.models import User


def register_user(services, telegram_id: int = IVAN, group_id: int | None = 1) -> User:
    async def scenario() -> User:
        await services.users.register(telegram_id, "ivan", "Иван Иванов")
        if group_id is None:
            user = await services.users.get(telegram_id)
            assert user is not None
            return user
        return await services.users.set_group(telegram_id, group_id)

    return run_async(scenario())


def job_times(services) -> dict[int, tuple[int, int]]:
    """Час и минута ближайшего запуска для каждого запланированного пользователя."""
    return {
        int(job.id.removeprefix("reminder_")): (job.next_run_time.hour, job.next_run_time.minute)
        for job in services.reminders.scheduler.get_jobs()
    }


def with_scheduler(services, scenario) -> None:
    """Выполняет сценарий при запущенном планировщике и останавливает его."""

    async def run() -> None:
        services.reminders.start()
        try:
            await scenario()
        finally:
            await services.reminders.shutdown()

    run_async(run())


def test_reminder_text_has_greeting_schedule_and_due_homework(services) -> None:
    register_user(services)
    monday = date(2026, 12, 21)  # 1-я неделя; демо-задание №3 сдать в этот день

    text = run_async(services.reminders.build_reminder(IVAN, monday))

    schedule, homework = text.split("📚 Задания со сроком сегодня и завтра:")
    assert text.startswith("☀️ Доброе утро, Иван! Сегодня 21.12 (понедельник).")
    assert "📅 Расписание на сегодня, 21.12 (понедельник) · 1-я неделя (нечётная)" in schedule
    assert "3. 11:20–12:50 — Интернет-технологии (лекция), ауд. 215" in schedule
    assert "Интернет-технологии — Прочитать лекцию 5 и составить 5 вопросов (сегодня)" in homework
    assert "Операционные системы" not in homework  # срок 19.12 — не сегодня и не завтра


def test_reminder_text_for_day_without_lessons_and_without_group(services) -> None:
    register_user(services)
    saturday = date(2026, 12, 19)  # пар нет, демо-задание №2 сдать сегодня

    text = run_async(services.reminders.build_reminder(IVAN, saturday))
    assert "Занятий нет" in text and "Операционные системы" in text

    run_async(services.users.set_group(IVAN, None))
    text = run_async(services.reminders.build_reminder(IVAN, saturday))
    assert "Группа не выбрана" in text and "Расписание" not in text


def test_reminder_is_skipped_for_disabled_or_unknown_user(services) -> None:
    register_user(services)
    run_async(services.users.set_reminders_enabled(IVAN, False))
    assert run_async(services.reminders.build_reminder(IVAN, TODAY)) is None
    assert run_async(services.reminders.build_reminder(999, TODAY)) is None


def test_restore_all_rebuilds_jobs_from_database(services) -> None:
    register_user(services, IVAN)
    register_user(services, 1002)
    run_async(services.users.set_reminder_time(1002, "06:30"))
    run_async(services.users.set_reminders_enabled(IVAN, False))

    async def scenario() -> None:
        await services.reminders.restore_all()  # «перезапуск бота»: задания берутся из БД
        assert job_times(services) == {1002: (6, 30)}  # у Ивана напоминания выключены — его нет
        next_run = services.reminders.scheduler.get_job("reminder_1002").next_run_time
        assert next_run.utcoffset() == timedelta(hours=5)  # Asia/Yekaterinburg

        await services.users.set_reminders_enabled(IVAN, True)  # включил и снова перезапустил бота
        await services.reminders.restore_all()
        assert job_times(services) == {IVAN: (7, 0), 1002: (6, 30)}

    with_scheduler(services, scenario)


def test_sync_user_follows_settings(services) -> None:
    register_user(services)

    async def scenario() -> None:
        await services.reminders.sync_user(IVAN)
        assert job_times(services) == {IVAN: (7, 0)}

        await services.users.set_reminder_time(IVAN, "05:45")
        await services.reminders.sync_user(IVAN)
        assert job_times(services) == {IVAN: (5, 45)}

        await services.users.set_reminders_enabled(IVAN, False)
        await services.reminders.sync_user(IVAN)
        assert job_times(services) == {}
        await services.reminders.sync_user(IVAN)  # повторно — без ошибки
        await services.reminders.sync_user(999)  # незарегистрированный — без ошибки

    with_scheduler(services, scenario)


def test_reminder_is_delivered_and_survives_restart(services) -> None:
    async def scenario(env) -> None:
        services.reminders.start()
        try:
            ivan = await register(env, IVAN, 1)
            assert services.reminders.scheduled_users() == [IVAN]  # /start сразу планирует напоминание
            services.reminders.bot = env.bot
            await services.reminders.send(IVAN)
            assert_replied(
                ivan, "Доброе утро, Иван", "Расписание на сегодня", "📚 Задания со сроком сегодня и завтра"
            )

            # «перезапуск»: планировщик пуст, настройки берутся из БД
            services.reminders.scheduler.remove_all_jobs()
            assert services.reminders.scheduled_users() == []
            await services.reminders.restore_all()
            assert services.reminders.scheduled_users() == [IVAN]
        finally:
            await services.reminders.shutdown()

    run_scenario(services, scenario)


class BlockedBot:
    """Заглушка бота, у которого пользователь нажал «Заблокировать»."""

    async def send_message(self, chat_id: int, text: str) -> None:
        raise TelegramForbiddenError(
            method=SendMessage(chat_id=chat_id, text=text), message="Forbidden: bot was blocked by the user"
        )


def test_blocked_user_loses_reminders(services) -> None:
    register_user(services)
    services.reminders.bot = BlockedBot()

    async def scenario() -> None:
        await services.reminders.sync_user(IVAN)
        await services.reminders.send(IVAN)
        assert not (await services.users.get(IVAN)).reminders_enabled
        assert services.reminders.scheduled_users() == []

    with_scheduler(services, scenario)
