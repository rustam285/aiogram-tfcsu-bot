"""Утренние напоминания: APScheduler (AsyncIOScheduler); расписание заданий строится по SQLite."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config import parse_hhmm
from db.models import User
from services.homework import HomeworkService
from services.schedule import WEEKDAY_NAMES, ScheduleService, format_date
from services.texts import split_message
from services.users import UserService

logger = logging.getLogger(__name__)

# Напоминание, пропущенное из-за короткой паузы планировщика, всё равно уйдёт в течение 2 минут
MISFIRE_GRACE_SECONDS = 120


class ReminderService:
    """По одному заданию cron на пользователя; источник правды — настройки в БД."""

    def __init__(
        self,
        *,
        bot: Bot,
        users: UserService,
        schedule: ScheduleService,
        homework: HomeworkService,
        timezone: ZoneInfo,
    ) -> None:
        """Сохраняет зависимости и создаёт планировщик в часовом поясе проекта (без запуска)."""
        self.bot = bot
        self.users = users
        self.schedule = schedule
        self.homework = homework
        self.timezone = timezone
        self.scheduler = AsyncIOScheduler(timezone=timezone)

    @staticmethod
    def _job_id(telegram_id: int) -> str:
        """Строит id задания пользователя в планировщике; по нему его находят и заменяют."""
        return f"reminder_{telegram_id}"

    # -- жизненный цикл ---------------------------------------------------------------

    async def restore_all(self) -> None:
        """Перестраивает задания планировщика по БД — вызывается при старте бота."""
        self.scheduler.remove_all_jobs()
        enabled = await self.users.with_reminders()
        for user in enabled:
            self._schedule(user)
        logger.info("Напоминания восстановлены из БД: %d чел.", len(enabled))

    def start(self) -> None:
        """Запускает планировщик, если он ещё не работает.

        До start() задания остаются отложенными (pending APScheduler): время ближайшего
        запуска (next_run_time) ещё не вычислено, и выполняться они не будут — тесты
        планировщика поэтому сначала вызывают start().
        """
        if not self.scheduler.running:
            self.scheduler.start()

    async def shutdown(self) -> None:
        """Останавливает планировщик и дожидается остановки.

        AsyncIOScheduler выполняет shutdown отложенно (через call_soon_threadsafe), поэтому
        после вызова отдаём управление циклу событий — иначе остановка бота завершилась бы
        раньше, чем планировщик действительно остановился.
        """
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            await asyncio.sleep(0)

    async def sync_user(self, telegram_id: int) -> None:
        """Приводит задание пользователя в соответствие с его настройками в БД."""
        user = await self.users.get(telegram_id)
        if user is not None and user.reminders_enabled:
            self._schedule(user)
        else:
            self._remove(telegram_id)

    def scheduled_users(self) -> list[int]:
        """Telegram ID пользователей, у которых запланировано напоминание, по возрастанию.

        До start() все задания отложенные (pending): get_jobs() их возвращает, но времени
        ближайшего запуска (next_run_time) у них ещё нет.
        """
        return sorted(int(job.id.removeprefix("reminder_")) for job in self.scheduler.get_jobs())

    def _schedule(self, user: User) -> None:
        """Ставит задание cron на время напоминания пользователя, заменяя прежнее задание.

        replace_existing=True — повторная установка не падает с ConflictingIdError;
        coalesce=True — накопившиеся пропуски выполняются одним запуском.
        """
        hour, minute = parse_hhmm(user.reminder_time)
        self.scheduler.add_job(
            self.send,
            CronTrigger(hour=hour, minute=minute, timezone=self.timezone),
            id=self._job_id(user.telegram_id),
            args=[user.telegram_id],
            replace_existing=True,
            coalesce=True,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )

    def _remove(self, telegram_id: int) -> None:
        """Снимает задание пользователя; задания может и не быть — это не ошибка."""
        try:
            self.scheduler.remove_job(self._job_id(telegram_id))
        except JobLookupError:
            pass  # задания не было — например, напоминания выключали повторно

    # -- отправка ---------------------------------------------------------------------

    async def send(self, telegram_id: int) -> None:
        """Задание планировщика: собирает и отправляет напоминание одному пользователю."""
        text = await self.build_reminder(telegram_id, datetime.now(self.timezone).date())
        if text is None:
            return
        try:
            for part in split_message(text):
                await self.bot.send_message(telegram_id, part)
        except TelegramForbiddenError:
            # Пользователь заблокировал бота — напоминания больше не понадобятся
            logger.info("Пользователь %s заблокировал бота — напоминания выключены", telegram_id)
            await self.users.set_reminders_enabled(telegram_id, False)
            self._remove(telegram_id)
        except TelegramAPIError as e:
            logger.error("Не удалось отправить напоминание пользователю %s: %s", telegram_id, e)

    async def build_reminder(self, telegram_id: int, today: date) -> str | None:
        """Текст напоминания: приветствие, расписание на сегодня и ДЗ со сроком сегодня/завтра.

        None — если пользователь удалил настройки (нет в БД) или выключил напоминания.
        """
        user = await self.users.get(telegram_id)
        if user is None or not user.reminders_enabled:
            return None

        weekday = WEEKDAY_NAMES[today.isoweekday()]
        lines = [
            f"☀️ Доброе утро, {user.first_name}! Сегодня {format_date(today)} ({weekday}).",
            "",
        ]
        group = None
        if user.group_id is not None:
            group = await self.schedule.groups.get_by_id(user.group_id)
        if group is None:
            lines.append(
                "Группа не выбрана — нажмите /start, чтобы выбрать её. "
                "Тогда здесь будет расписание на день."
            )
            return "\n".join(lines)

        lines.append(await self.schedule.day_text(group, today, today, caption="сегодня"))
        lines.append("")
        lines.append(await self.homework.due_soon_text(group, today))
        return "\n".join(lines)
