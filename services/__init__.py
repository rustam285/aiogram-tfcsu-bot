"""Сервисный слой: бизнес-логика бота. Хендлеры только передают сюда ввод пользователя."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from aiogram import Bot

from config import Settings
from db.database import Database
from services.admin import AdminService
from services.homework import HomeworkService
from services.reminders import ReminderService
from services.schedule import ScheduleService
from services.users import UserService


@dataclass
class Services:
    """Все сервисы бота; попадает в хендлеры через параметр `svc`."""

    settings: Settings
    db: Database
    users: UserService
    schedule: ScheduleService
    homework: HomeworkService
    admin: AdminService
    reminders: ReminderService

    def now(self) -> datetime:
        """Текущее время в часовом поясе проекта (TIMEZONE)."""
        return datetime.now(self.settings.timezone)

    def today(self) -> date:
        """«Сегодня» в часовом поясе проекта — единственный источник даты для бизнес-логики.

        Тесты подменяют этот метод фиксированной датой, поэтому хендлеры и сервисы берут
        дату только отсюда. Единственное исключение — ReminderService.send: у него нет
        ссылки на Services, и он сам вызывает datetime.now(self.timezone).
        """
        return self.now().date()


def create_services(settings: Settings, db: Database, bot: Bot) -> Services:
    """Собирает сервисы. Bot нужен только напоминаниям — чтобы отправлять сообщения."""
    users = UserService(db, settings)
    schedule = ScheduleService(db)
    homework = HomeworkService(db)
    admin = AdminService(db, settings)
    reminders = ReminderService(
        bot=bot,
        users=users,
        schedule=schedule,
        homework=homework,
        timezone=settings.timezone,
    )
    return Services(
        settings=settings,
        db=db,
        users=users,
        schedule=schedule,
        homework=homework,
        admin=admin,
        reminders=reminders,
    )
