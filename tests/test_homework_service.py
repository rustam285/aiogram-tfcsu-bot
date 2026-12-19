"""Сервис домашних заданий на настоящей временной базе: общие задания группы и права (п. 12–14 ТЗ)."""

from datetime import date

import pytest

from conftest import TODAY, run_async
from db.models import User
from services.exceptions import NotFoundError, PermissionDeniedError, ValidationError


@pytest.fixture
def ivan(services) -> User:
    async def prepare() -> User:
        await services.users.register(1001, "ivan", "Иван")
        return await services.users.set_group(1001, 1)

    return run_async(prepare())


@pytest.fixture
def maria(services) -> User:
    async def prepare() -> User:
        await services.users.register(1002, "maria", "Мария")
        return await services.users.set_group(1002, 2)

    return run_async(prepare())


@pytest.fixture
def admin(services) -> User:
    return run_async(services.users.register(5, "admin", "Админ"))


def test_added_homework_is_shared_with_the_group(services, ivan, maria) -> None:
    async def scenario() -> tuple[str, str, str]:
        homework = await services.homework.add(ivan, "Физика", "Глава 3", date(2026, 12, 22))
        group_201 = await services.schedule.groups.get_by_id(1)
        group_202 = await services.schedule.groups.get_by_id(2)
        return (
            homework,
            await services.homework.list_text(group_201, TODAY),
            await services.homework.list_text(group_202, TODAY),
        )

    homework, same_group, other_group = run_async(scenario())
    assert homework.created_by == ivan.telegram_id and homework.group_id == 1
    assert "#6 Физика — Глава 3" in same_group  # id 1–5 заняты демо-заданиями
    assert "#6" not in other_group


def test_add_requires_group(services) -> None:
    async def scenario() -> None:
        user = await services.users.register(1001, "ivan", "Иван")
        with pytest.raises(NotFoundError, match="Сначала выберите группу"):
            await services.homework.add(user, "Физика", "Глава 3", TODAY)

    run_async(scenario())


def test_mark_done_and_delete_rights(services, ivan, maria, admin) -> None:
    async def scenario() -> None:
        homework = await services.homework.add(ivan, "Физика", "Глава 3", date(2026, 12, 22))
        # чужой студент не может отметить выполненным и удалить
        for action in (services.homework.mark_done, services.homework.delete):
            with pytest.raises(PermissionDeniedError, match="только автор или администратор"):
                await action(maria, homework.id)
        # повторное «готово» и чужое демо-задание
        await services.homework.mark_done(ivan, homework.id)
        with pytest.raises(ValidationError, match="уже отмечено"):
            await services.homework.mark_done(ivan, homework.id)
        with pytest.raises(PermissionDeniedError):
            await services.homework.delete(ivan, 1)  # демо-задание добавлено не Иваном
        # администратор может удалить любое задание, в том числе выполненное
        assert (await services.homework.delete(admin, homework.id)).id == homework.id
        assert await services.homework.homework.get(homework.id) is None
        assert (await services.homework.delete(admin, 1)).id == 1

    run_async(scenario())


def test_done_homework_disappears_from_lists(services, admin) -> None:
    async def scenario() -> tuple[str, str]:
        group = await services.schedule.groups.get_by_id(1)
        await services.homework.mark_done(admin, 2)  # демо-задание может закрыть только администратор
        return await services.homework.list_text(group, TODAY), await services.homework.deadlines_text(group, TODAY)

    homework_list, deadlines = run_async(scenario())
    assert "#2" not in homework_list
    assert "19.12 — Операционные системы" not in deadlines
    assert "#1" in homework_list and "18.12 — Математическая логика" in deadlines


def test_unknown_homework_id(services, ivan) -> None:
    async def scenario() -> None:
        with pytest.raises(NotFoundError, match="id 999 не найдено"):
            await services.homework.mark_done(ivan, 999)
        with pytest.raises(NotFoundError):
            await services.homework.delete(ivan, 999)

    run_async(scenario())


def test_due_soon_text_covers_today_and_tomorrow_only(services, ivan) -> None:
    async def scenario() -> str:
        group = await services.schedule.groups.get_by_id(1)
        await services.homework.add(ivan, "Физика", "На завтра", date(2026, 12, 20))
        await services.homework.add(ivan, "Химия", "Послезавтра", date(2026, 12, 21))
        return await services.homework.due_soon_text(group, TODAY)

    text = run_async(scenario())
    assert "Операционные системы — Подготовиться к тесту по процессам и потокам (сегодня)" in text
    assert "Физика — На завтра (завтра)" in text
    assert "Химия" not in text
    assert "Дифференциальные" not in text  # срок +5 дней
