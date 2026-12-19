"""Сервис панели администратора: группы, пары, роли — проверки ввода и граничные случаи."""

import pytest

from conftest import run_async
from db.models import ROLE_ADMIN, ROLE_STUDENT
from services.exceptions import (
    AlreadyExistsError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)


def test_group_create_rename_and_uniqueness(services) -> None:
    async def scenario() -> None:
        created = await services.admin.create_group("  ТСПД-203  ")
        assert created.name == "ТСПД-203"
        with pytest.raises(AlreadyExistsError, match="уже существует"):
            await services.admin.create_group("тспд-203")  # без учёта регистра
        renamed = await services.admin.rename_group(created.id, "ТСПД-301")
        assert renamed.id == created.id and renamed.name == "ТСПД-301"
        assert (await services.admin.create_group("ТСПД-203")).name == "ТСПД-203"  # имя освободилось
        with pytest.raises(AlreadyExistsError):
            await services.admin.rename_group(created.id, "ТСПД-201")

    run_async(scenario())


def test_group_name_validation(services) -> None:
    async def scenario() -> None:
        for name in ("", "   ", "x" * 65):
            with pytest.raises(ValidationError):
                await services.admin.create_group(name)
        with pytest.raises(NotFoundError):
            await services.admin.rename_group(999, "Новая")
        with pytest.raises(NotFoundError):
            await services.admin.delete_group(999)

    run_async(scenario())


def test_group_counts(services) -> None:
    async def scenario() -> tuple[int, int]:
        return await services.admin.group_counts(1)

    assert run_async(scenario()) == (28, 4)


def test_lesson_add_cleans_fields(services) -> None:
    async def scenario() -> None:
        lesson = await services.admin.add_lesson(
            1,
            weekday=7,
            week_number=None,
            pair_number=8,
            subject="  Астрономия  ",
            lesson_type="   ",
            room="",
            teacher=" Доцент ",
        )
        assert (lesson.weekday, lesson.week_number, lesson.pair_number) == (7, None, 8)
        assert (lesson.subject, lesson.lesson_type, lesson.room, lesson.teacher) == (
            "Астрономия",
            None,
            None,
            "Доцент",
        )
        with pytest.raises(ValidationError, match="Предмет не может быть пустым"):
            await services.admin.add_lesson(
                1, weekday=1, week_number=1, pair_number=1, subject="  ",
                lesson_type=None, room=None, teacher=None,
            )
        with pytest.raises(ValidationError, match="Аудитория слишком длинное"):
            await services.admin.add_lesson(
                1, weekday=1, week_number=1, pair_number=1, subject="X",
                lesson_type=None, room="a" * 41, teacher=None,
            )
        with pytest.raises(NotFoundError):
            await services.admin.add_lesson(
                999, weekday=1, week_number=1, pair_number=1, subject="X",
                lesson_type=None, room=None, teacher=None,
            )

    run_async(scenario())


def test_lesson_update_and_delete(services) -> None:
    async def scenario() -> None:
        lesson = await services.admin.add_lesson(
            1, weekday=1, week_number=1, pair_number=1, subject="X",
            lesson_type=None, room=None, teacher=None,
        )
        updated = await services.admin.update_lesson(
            lesson.id, subject=" Физика ", room="  ", teacher="Иванов"
        )
        assert (updated.subject, updated.room, updated.teacher) == ("Физика", None, "Иванов")
        with pytest.raises(ValidationError):
            await services.admin.update_lesson(lesson.id, subject=" ")
        with pytest.raises(ValueError, match="неизвестные поля"):  # программная ошибка, не ввод пользователя
            await services.admin.update_lesson(lesson.id, group_id=2)
        assert (await services.admin.delete_lesson(lesson.id)).id == lesson.id
        with pytest.raises(NotFoundError):
            await services.admin.delete_lesson(lesson.id)

    run_async(scenario())


def test_roles(services) -> None:
    async def scenario() -> None:
        with pytest.raises(NotFoundError, match="хотя бы раз нажать /start"):
            await services.admin.grant_admin(1001)
        user = await services.users.register(1001, "ivan", "Иван")
        assert user.role == ROLE_STUDENT
        assert (await services.admin.grant_admin(1001)).role == ROLE_ADMIN
        assert (await services.admin.revoke_admin(1001)).role == ROLE_STUDENT
        assert (await services.users.register(5, "root", "Root")).role == ROLE_ADMIN
        with pytest.raises(PermissionDeniedError, match="главного администратора"):
            await services.admin.revoke_admin(5)

    run_async(scenario())
