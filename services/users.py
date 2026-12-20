"""Пользователи: регистрация, выбор группы, настройки напоминаний."""

from __future__ import annotations

from db.database import Database
from db.models import User
from db.repository import UserRepository
from config import Settings


class UserService:
    """Регистрация при /start и настройки напоминаний одного пользователя."""

    def __init__(self, db: Database, settings: Settings) -> None:
        """Репозиторий пользователей и настройки: ADMIN_ID и время напоминания по умолчанию."""
        self.users = UserRepository(db)
        self.settings = settings

    async def register(self, telegram_id: int, username: str | None, full_name: str) -> User:
        """Регистрирует пользователя при /start (или обновляет имя и логин).

        Обычные настройки при этом сохраняются; пользователь с ADMIN_ID всегда админ.
        """
        return await self.users.upsert(
            telegram_id,
            username,
            full_name,
            is_root_admin=telegram_id == self.settings.admin_id,
            default_reminder_time=self.settings.default_reminder_time,
        )

    async def get(self, telegram_id: int) -> User | None:
        """Пользователь по Telegram ID; None — если он ещё не нажимал /start."""
        return await self.users.get(telegram_id)

    async def with_reminders(self) -> list[User]:
        """Пользователи с включёнными напоминаниями — для восстановления планировщика."""
        return await self.users.with_reminders()

    async def set_group(self, telegram_id: int, group_id: int) -> User:
        """Сохраняет выбранную группу в БД и возвращает обновлённого пользователя.

        На задание планировщика группа не влияет — оно строится только по времени
        напоминания, поэтому sync_user после смены группы не нужен.
        """
        return await self.users.set_group(telegram_id, group_id)

    async def toggle_reminders(self, user: User) -> User:
        """Включает выключенные напоминания и наоборот."""
        return await self.set_reminders_enabled(user.telegram_id, not user.reminders_enabled)

    async def set_reminders_enabled(self, telegram_id: int, enabled: bool) -> User:
        """Включает или выключает напоминания в БД; возвращает обновлённого пользователя.

        Задание планировщика этот метод не меняет — синхронизацией занимается
        ReminderService.sync_user, который хендлер вызывает после записи.
        """
        return await self.users.set_reminders_enabled(telegram_id, enabled)

    async def set_reminder_time(self, telegram_id: int, reminder_time: str) -> User:
        """Сохраняет время напоминания и возвращает обновлённого пользователя.

        Формат ЧЧ:ММ проверяет хендлер через parse_hhmm — сюда приходит уже
        нормализованная строка вида «07:30».
        """
        return await self.users.set_reminder_time(telegram_id, reminder_time)
