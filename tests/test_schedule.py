"""Форматирование расписания и выборка пар с учётом чётности недели (п. 4, 6–8 ТЗ)."""

from datetime import date

import pytest

from conftest import TODAY, run_async
from db.models import Lesson
from services.schedule import (
    PAIR_TIMES,
    format_date,
    format_day,
    format_lesson,
    format_week,
    lessons_for,
)


def make_lesson(**overrides: object) -> Lesson:
    base: dict = dict(
        id=1,
        group_id=1,
        weekday=1,
        week_number=None,
        pair_number=3,
        subject="Интернет-технологии",
        lesson_type="лекция",
        room="215",
        teacher=None,
    )
    return Lesson(**{**base, **overrides})


def test_pair_times_constant() -> None:
    assert len(PAIR_TIMES) == 8
    assert PAIR_TIMES[1] == "08:00–09:30"
    assert PAIR_TIMES[4] == "13:15–14:45"
    assert PAIR_TIMES[8] == "19:55–21:25"


def test_format_lesson_with_all_fields() -> None:
    lesson = make_lesson(teacher="Иванов И. И.")
    assert (
        format_lesson(lesson)
        == "3. 11:20–12:50 — Интернет-технологии (лекция), ауд. 215, преп. Иванов И. И."
    )


def test_format_lesson_skips_missing_optional_fields() -> None:
    assert format_lesson(make_lesson(pair_number=1, lesson_type=None, room=None)) == (
        "1. 08:00–09:30 — Интернет-технологии"
    )


def test_format_day_without_lessons() -> None:
    text = format_day("ТСПД-201", date(2026, 12, 19), 2, [], today=TODAY, caption="сегодня")
    assert text == (
        "📅 Расписание на сегодня, 19.12 (суббота) · 2-я неделя (чётная)\n"
        "Группа: ТСПД-201\n"
        "\n"
        "Занятий нет"
    )


def test_format_day_with_lessons() -> None:
    lessons = [make_lesson(pair_number=4), make_lesson(pair_number=1, lesson_type=None, room=None)]
    text = format_day("ТСПД-202", date(2027, 1, 4), 2, lessons, today=TODAY)
    lines = text.splitlines()
    assert lines[0] == "📅 Расписание на 04.01.2027 (понедельник) · 2-я неделя (чётная)"
    assert lines[1] == "Группа: ТСПД-202"
    assert lines[3:] == [
        "4. 13:15–14:45 — Интернет-технологии (лекция), ауд. 215",
        "1. 08:00–09:30 — Интернет-технологии",
    ]


def test_format_date() -> None:
    assert format_date(date(2026, 12, 5), TODAY) == "05.12"
    assert format_date(date(2027, 1, 4), TODAY) == "04.01.2027"  # другой год — с годом
    assert format_date(date(2026, 12, 5)) == "05.12"  # без ориентира — как в текущем году


def test_format_week_has_every_day_in_order() -> None:
    monday, tuesday = date(2026, 12, 21), date(2026, 12, 22)
    days = [(monday, [make_lesson()]), (tuesday, [])]
    text = format_week("ТСПД-201", days, 1, TODAY)
    assert text == (
        "🗓 Расписание группы ТСПД-201\n"
        "Неделя 21.12–22.12 · 1-я неделя (нечётная)\n"
        "\n"
        "📆 Понедельник, 21.12\n"
        "3. 11:20–12:50 — Интернет-технологии (лекция), ауд. 215\n"
        "\n"
        "📆 Вторник, 22.12\n"
        "Занятий нет"
    )


@pytest.mark.parametrize(
    ("weekday", "week", "expected_ids"),
    [
        (1, 1, [1, 3]),  # пара обеих недель + пара нечётной недели
        (1, 2, [1, 2]),  # пара обеих недель + пара чётной недели
        (2, 1, [4]),  # другой день недели
        (2, 2, []),  # пара 4 задана только на нечётной неделе
    ],
)
def test_lessons_for_filters_by_weekday_and_parity(weekday: int, week: int, expected_ids: list[int]) -> None:
    lessons = [
        make_lesson(id=2, week_number=2, pair_number=1),
        make_lesson(id=1, week_number=None, pair_number=1),
        make_lesson(id=3, week_number=1, pair_number=3),
        make_lesson(id=4, week_number=1, pair_number=1, weekday=2),
    ]
    assert [lesson.id for lesson in lessons_for(lessons, weekday, week)] == expected_ids


# -- сервис: настоящая база с демо-данными --------------------------------------------


def test_day_text_follows_week_parity(services) -> None:
    async def scenario() -> tuple[str, str, str]:
        group = await services.schedule.groups.get_by_id(1)
        odd = await services.schedule.day_text(group, date(2026, 12, 21), TODAY)
        even = await services.schedule.day_text(group, date(2026, 12, 28), TODAY)
        empty = await services.schedule.day_text(group, date(2026, 12, 19), TODAY, caption="сегодня")
        return odd, even, empty

    odd, even, empty = run_async(scenario())
    assert "3. 11:20–12:50 — Интернет-технологии (лекция), ауд. 215" in odd
    assert "1-я неделя (нечётная)" in odd and "Математическая логика" not in odd
    assert "2. 09:40–11:10 — Математическая логика и теория алгоритмов (лекция), ауд. 209" in even
    assert "2-я неделя (чётная)" in even and "Интернет-технологии" not in even
    assert "Расписание на сегодня, 19.12 (суббота)" in empty and empty.endswith("Занятий нет")


def test_week_text_lists_monday_to_saturday(services) -> None:
    async def scenario() -> str:
        group = await services.schedule.groups.get_by_id(1)
        return await services.schedule.week_text(group, TODAY)

    text = run_async(scenario())
    assert "Неделя 14.12–19.12 · 2-я неделя (чётная)" in text
    for weekday in ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"):
        assert f"📆 {weekday}" in text
    assert "Воскресенье" not in text  # в воскресенье пар нет — день не показывается
    assert "Математическая логика и теория алгоритмов (лекция), ауд. 209" in text
    assert text.endswith("📆 Суббота, 19.12\nЗанятий нет")


def test_week_text_adds_sunday_only_when_it_has_lessons(services) -> None:
    async def scenario() -> tuple[str, str]:
        group = await services.schedule.groups.get_by_id(1)
        before = await services.schedule.week_text(group, TODAY)
        await services.admin.add_lesson(
            group.id,
            weekday=7,
            week_number=2,
            pair_number=1,
            subject="Астрономия",
            lesson_type=None,
            room=None,
            teacher=None,
        )
        return before, await services.schedule.week_text(group, TODAY)

    before, after = run_async(scenario())
    assert "Воскресенье" not in before
    assert after.endswith("📆 Воскресенье, 20.12\n1. 08:00–09:30 — Астрономия")
