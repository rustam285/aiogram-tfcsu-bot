"""Слой доступа к данным: схема, WAL, каскады, репозитории и демо-данные."""

from dataclasses import replace
from datetime import date

import pytest

from conftest import TODAY, run_async
from db.database import BUSY_TIMEOUT_MS, Database
from db.repository import GroupRepository, HomeworkRepository, LessonRepository, UserRepository
from db.seed import DEMO_HOMEWORK, DEMO_LESSONS, seed_if_empty


async def pragma(database: Database, name: str) -> object:
    async with database.connect() as connection:
        return (await (await connection.execute(f"PRAGMA {name}")).fetchone())[0]


def test_schema_init_is_idempotent_and_uses_wal(database) -> None:
    async def scenario() -> None:
        await database.init_schema()  # схема уже создана приспособлением — повтор безопасен
        assert await pragma(database, "journal_mode") == "wal"
        assert await pragma(database, "busy_timeout") == BUSY_TIMEOUT_MS >= 5000
        assert await pragma(database, "foreign_keys") == 1

    run_async(scenario())


def test_foreign_keys_are_enforced(database) -> None:
    async def scenario() -> None:
        async with database.connect() as connection:
            await connection.execute(
                "INSERT INTO lessons (group_id, weekday, pair_number, subject) VALUES (999, 1, 1, 'X')"
            )

    with pytest.raises(Exception, match="FOREIGN KEY"):
        run_async(scenario())


def test_group_delete_cascades_and_resets_students(database) -> None:
    async def scenario() -> None:
        groups = GroupRepository(database)
        lessons = LessonRepository(database)
        homework = HomeworkRepository(database)
        users = UserRepository(database)
        group = await groups.create("ТСПД-101")
        await lessons.add(group.id, weekday=1, week_number=1, pair_number=1, subject="Физика")
        await lessons.add(group.id, weekday=2, week_number=None, pair_number=2, subject="Химия")
        await homework.add(group.id, "Физика", "Глава 1", date(2027, 1, 10), None)
        await users.upsert(1001, "ivan", "Иван", is_root_admin=False, default_reminder_time="07:00")
        await users.set_group(1001, group.id)

        assert await groups.delete(group.id) == 1

        assert await lessons.list_for_group(group.id) == []
        assert await homework.list_active(group.id) == []
        assert (await users.get(1001)).group_id is None
        assert await groups.get_by_id(group.id) is None

    run_async(scenario())


def test_lesson_update_accepts_only_known_fields(database) -> None:
    async def scenario() -> None:
        group = await GroupRepository(database).create("ТСПД-101")
        lessons = LessonRepository(database)
        lesson = await lessons.add(group.id, weekday=1, week_number=1, pair_number=1, subject="X")

        updated = await lessons.update(lesson.id, room="215", teacher="Иванов И.")
        assert updated == replace(lesson, room="215", teacher="Иванов И.")

        with pytest.raises(ValueError, match="неизвестные поля"):
            await lessons.update(lesson.id, id=999)
        assert await lessons.update(lesson.id) == updated  # пустой список полей ничего не меняет

        assert await lessons.delete(lesson.id) == 1
        assert await lessons.get(lesson.id) is None
        assert await lessons.update(lesson.id, room="1") is None  # пары больше нет

    run_async(scenario())


def test_lesson_order_within_a_day(database) -> None:
    async def scenario() -> tuple[list[tuple[int, int | None]], list[tuple[int, int | None]]]:
        group = await GroupRepository(database).create("ТСПД-101")
        lessons = LessonRepository(database)
        await lessons.add(group.id, weekday=1, week_number=2, pair_number=1, subject="Чётная")
        await lessons.add(group.id, weekday=1, week_number=None, pair_number=1, subject="Обе")
        await lessons.add(group.id, weekday=1, week_number=1, pair_number=3, subject="Нечётная")
        odd = await lessons.list_for_day(group.id, weekday=1, week_number=1)
        even = await lessons.list_for_day(group.id, weekday=1, week_number=2)
        return (
            [(lesson.pair_number, lesson.week_number) for lesson in odd],
            [(lesson.pair_number, lesson.week_number) for lesson in even],
        )

    odd, even = run_async(scenario())
    assert odd == [(1, None), (3, 1)]  # пара чётной недели не попадает в нечётную
    assert even == [(1, None), (1, 2)]  # «обе недели» попадает в любую; NULL-пара идёт первой


def test_user_upsert_keeps_settings_and_promotes_root_admin(database) -> None:
    async def scenario() -> None:
        group = await GroupRepository(database).create("ТСПД-101")
        users = UserRepository(database)
        first = await users.upsert(1001, "ivan", "Иван", is_root_admin=False, default_reminder_time="07:00")
        assert (first.role, first.reminders_enabled, first.reminder_time) == ("student", True, "07:00")

        await users.set_group(1001, group.id)
        await users.set_reminder_time(1001, "06:30")
        await users.set_reminders_enabled(1001, False)

        again = await users.upsert(
            1001, "ivan_new", "Иван Новиков", is_root_admin=False, default_reminder_time="07:00"
        )
        assert again.username == "ivan_new" and again.full_name == "Иван Новиков"
        assert again.role == "student"  # обычного пользователя /start не повышает
        assert again.group_id == group.id and again.reminder_time == "06:30" and not again.reminders_enabled

        promoted = await users.upsert(
            1001, "ivan_new", "Иван Новиков", is_root_admin=True, default_reminder_time="07:00"
        )
        assert promoted.role == "admin" and promoted.group_id == group.id  # роль выдана, настройки целы

        root = await users.upsert(5, "root", "Root", is_root_admin=True, default_reminder_time="08:00")
        assert root.role == "admin" and root.reminder_time == "08:00"
        assert [user.telegram_id for user in await users.with_reminders()] == [5]

    run_async(scenario())


def test_seed_is_idempotent(services, database) -> None:
    assert run_async(seed_if_empty(database, TODAY)) is False  # база уже заполнена приспособлением services


def test_seed_content_matches_the_reference() -> None:
    assert [name for name in DEMO_LESSONS] == ["ТСПД-201", "ТСПД-202"]
    week_1 = [row for row in DEMO_LESSONS["ТСПД-201"] if row[1] == 1]
    week_2 = [row for row in DEMO_LESSONS["ТСПД-201"] if row[1] == 2]
    assert len(week_1) == 14 and len(week_2) == 14  # как в week_schedule предыдущего бота
    assert all(1 <= row[0] <= 7 and 1 <= row[2] <= 8 for rows in DEMO_LESSONS.values() for row in rows)


def test_seeded_homework_dates_follow_today(database) -> None:
    shifts = sorted(shift for items in DEMO_HOMEWORK.values() for shift, _, _ in items)
    assert shifts == [-1, 0, 2, 2, 5]  # просроченное, на сегодня, +2 дня, +5 дней

    async def scenario() -> list[date]:
        assert await seed_if_empty(database, TODAY) is True
        return [item.due_date for item in await HomeworkRepository(database).list_active(1)]

    assert run_async(scenario()) == [date(2026, 12, 18), TODAY, date(2026, 12, 21), date(2026, 12, 24)]
