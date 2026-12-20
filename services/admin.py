"""Панель администратора: группы, пары, роли — с проверкой ввода."""

from __future__ import annotations

from typing import Any

from config import Settings
from db.database import Database
from db.models import ROLE_ADMIN, ROLE_STUDENT, Group, Lesson, User
from db.repository import GroupRepository, HomeworkRepository, LessonRepository, UserRepository
from services.exceptions import (
    AlreadyExistsError,
    PermissionDeniedError,
    expect_found,
)
from services.texts import clean_optional, clean_required

GROUP_NAME_LIMIT = 64
SUBJECT_LIMIT = 120
LESSON_TYPE_LIMIT = 20
ROOM_LIMIT = 40
TEACHER_LIMIT = 120

# Текстовые поля пары: (обязательное, лимит символов, название для сообщений об ошибке)
_TEXT_FIELDS: dict[str, tuple[bool, int, str]] = {
    "subject": (True, SUBJECT_LIMIT, "Предмет"),
    "lesson_type": (False, LESSON_TYPE_LIMIT, "Тип занятия"),
    "room": (False, ROOM_LIMIT, "Аудитория"),
    "teacher": (False, TEACHER_LIMIT, "Преподаватель"),
}


def _clean_text(field: str, value: str | None) -> str | None:
    """Обрезает пробелы и проверяет длину; пустое необязательное поле превращает в None."""
    required, limit, name = _TEXT_FIELDS[field]
    if required:
        return clean_required(value, limit, name)
    return clean_optional(value, limit, name)


class AdminService:
    """Группы, пары и роли; операции записи проверяют ввод и существование объекта."""

    def __init__(self, db: Database, settings: Settings) -> None:
        """Репозитории групп, пар, заданий и пользователей; settings нужен для проверки ADMIN_ID."""
        self.groups = GroupRepository(db)
        self.lessons = LessonRepository(db)
        self.homework = HomeworkRepository(db)
        self.users = UserRepository(db)
        self.settings = settings

    # -- группы -----------------------------------------------------------------------

    async def create_group(self, name: str) -> Group:
        """Создаёт группу; AlreadyExistsError — если имя уже занято (без учёта регистра)."""
        return await self._save_group_name(None, name)

    async def rename_group(self, group_id: int, name: str) -> Group:
        """Переименовывает группу.

        NotFoundError — если группа уже удалена; AlreadyExistsError — если новое имя
        занято другой группой (без учёта регистра).
        """
        await self.get_group(group_id)
        return await self._save_group_name(group_id, name)

    async def get_group(self, group_id: int) -> Group:
        """Группа по id; NotFoundError — если её уже удалили из панели."""
        return expect_found(
            await self.groups.get_by_id(group_id),
            "Группа не найдена — возможно, она уже удалена.",
        )

    async def delete_group(self, group_id: int) -> Group:
        """Удаляет группу; её пары и задания удаляются каскадом (ON DELETE CASCADE)."""
        group = await self.get_group(group_id)
        await self.groups.delete(group_id)
        return group

    async def group_counts(self, group_id: int) -> tuple[int, int]:
        """Сколько у группы пар и домашних заданий — для подтверждения удаления."""
        return await self.lessons.count(group_id), await self.homework.count(group_id)

    async def _save_group_name(self, group_id: int | None, raw: str) -> Group:
        """Создаёт группу (group_id=None) или переименовывает существующую.

        Уникальность имени проверяется без учёта регистра (casefold); AlreadyExistsError,
        если такое имя оказалось у другой группы.
        """
        name = clean_required(raw, GROUP_NAME_LIMIT, "Название группы")
        folded = name.casefold()
        for other in await self.groups.get_all():
            if other.id != group_id and other.name.casefold() == folded:
                raise AlreadyExistsError(f"Группа «{other.name}» уже существует.")
        if group_id is None:
            return await self.groups.create(name)
        await self.groups.rename(group_id, name)
        return await self.get_group(group_id)

    # -- пары -------------------------------------------------------------------------

    async def add_lesson(
        self,
        group_id: int,
        *,
        weekday: int,
        week_number: int | None,
        pair_number: int,
        subject: str | None,
        lesson_type: str | None,
        room: str | None,
        teacher: str | None,
    ) -> Lesson:
        """Добавляет пару группе; NotFoundError — если группа не существует.

        Текстовые поля чистятся и проверяются по лимитам _TEXT_FIELDS; ValidationError —
        при пустом предмете или превышении лимита.
        """
        await self.get_group(group_id)
        return await self.lessons.add(
            group_id,
            weekday=weekday,
            week_number=week_number,
            pair_number=pair_number,
            subject=_clean_text("subject", subject),
            lesson_type=_clean_text("lesson_type", lesson_type),
            room=_clean_text("room", room),
            teacher=_clean_text("teacher", teacher),
        )

    async def update_lesson(self, lesson_id: int, **fields: Any) -> Lesson:
        """Изменяет отдельные поля пары; имена полей — из db.repository.LESSON_FIELDS."""
        await self.get_lesson(lesson_id)
        cleaned = {
            name: _clean_text(name, value) if name in _TEXT_FIELDS else value
            for name, value in fields.items()
        }
        updated = await self.lessons.update(lesson_id, **cleaned)
        return expect_found(updated, "Пара не найдена — возможно, она уже удалена.")

    async def get_lesson(self, lesson_id: int) -> Lesson:
        """Пара по id; NotFoundError — если она уже удалена."""
        return expect_found(
            await self.lessons.get(lesson_id),
            "Пара не найдена — возможно, она уже удалена.",
        )

    async def delete_lesson(self, lesson_id: int) -> Lesson:
        """Удаляет пару и возвращает её состояние до удаления."""
        lesson = await self.get_lesson(lesson_id)
        await self.lessons.delete(lesson_id)
        return lesson

    # -- роли -------------------------------------------------------------------------

    async def grant_admin(self, telegram_id: int) -> User:
        """Выдаёт роль администратора; NotFoundError — если пользователь ни разу не нажимал /start."""
        await self._get_user(telegram_id)
        return await self.users.set_role(telegram_id, ROLE_ADMIN)

    async def revoke_admin(self, telegram_id: int) -> User:
        """Снимает роль администратора.

        PermissionDeniedError — если это главный администратор (ADMIN_ID из .env);
        NotFoundError — если пользователь не найден.
        """
        if telegram_id == self.settings.admin_id:
            raise PermissionDeniedError(
                "Нельзя снять роль у главного администратора (ADMIN_ID из .env)."
            )
        await self._get_user(telegram_id)
        return await self.users.set_role(telegram_id, ROLE_STUDENT)

    async def _get_user(self, telegram_id: int) -> User:
        """Пользователь по Telegram ID; NotFoundError — если он ни разу не нажимал /start."""
        return expect_found(
            await self.users.get(telegram_id),
            "Пользователь с таким Telegram ID не найден. Он должен хотя бы раз нажать /start.",
        )
