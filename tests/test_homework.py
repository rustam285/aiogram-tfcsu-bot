"""Домашние задания: срок ДД.ММ.ГГГГ, пометки «осталось N дн.» / «ПРОСРОЧЕНО», форматирование (п. 9–11 ТЗ)."""

from datetime import date

import pytest

from conftest import TODAY
from db.models import Homework
from services.exceptions import ValidationError
from services.homework import (
    due_label,
    due_short,
    format_deadlines,
    format_due_soon,
    format_homework,
    format_homework_list,
    parse_due_date,
    plural_days,
)


def make_homework(homework_id: int = 1, due: date = date(2026, 12, 21), **overrides: object) -> Homework:
    base: dict = dict(
        id=homework_id,
        group_id=1,
        subject="Физика",
        description="Глава 3, задачи 1–5",
        due_date=due,
        created_by=1001,
        created_at="",
        is_done=False,
        done_at=None,
    )
    return Homework(**{**base, **overrides})


@pytest.mark.parametrize(
    "text",
    ["05.03.2027", "5.3.2027", "  05.03.2027  ", "05/03/2027", "05-03-2027", "19.12.2026"],
)
def test_parse_due_date_accepts_valid_input(text: str) -> None:
    expected = TODAY if text == "19.12.2026" else date(2027, 3, 5)
    assert parse_due_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "message_part"),
    [
        ("01.01.2020", "не может быть в прошлом"),  # вчерашний день тоже прошлое
        ("18.12.2026", "не может быть в прошлом"),
        ("31.02.2027", "Такой даты не существует"),
        ("05.03.27", "формат"),  # двузначный год
        ("2027-03-05", "формат"),
        ("завтра", "формат"),
        ("", "формат"),
        (None, "формат"),
    ],
)
def test_parse_due_date_rejects_invalid_input(text: str | None, message_part: str) -> None:
    with pytest.raises(ValidationError, match=message_part):
        parse_due_date(text, TODAY)


def test_past_date_message_names_today() -> None:
    with pytest.raises(ValidationError, match="сегодня 19.12.2026"):
        parse_due_date("18.12.2026", TODAY)


@pytest.mark.parametrize(
    ("number", "word"),
    [(1, "день"), (2, "дня"), (5, "дней"), (11, "дней"), (14, "дней"), (21, "день"), (22, "дня"), (111, "дней")],
)
def test_plural_days(number: int, word: str) -> None:
    assert plural_days(number) == word


def test_due_label() -> None:
    assert due_label(date(2026, 12, 15), TODAY) == "ПРОСРОЧЕНО"
    assert due_label(TODAY, TODAY) == "срок сегодня"
    assert due_label(date(2026, 12, 20), TODAY) == "срок завтра"
    assert due_label(date(2026, 12, 21), TODAY) == "осталось 2 дня"
    assert due_label(date(2026, 12, 24), TODAY) == "осталось 5 дней"
    assert due_label(date(2026, 12, 31), TODAY) == "осталось 12 дней"


def test_due_short() -> None:
    assert due_short(date(2026, 12, 16), TODAY) == "ПРОСРОЧЕНО на 3 дн."
    assert due_short(TODAY, TODAY) == "сегодня"
    assert due_short(date(2026, 12, 20), TODAY) == "завтра"
    assert due_short(date(2026, 12, 24), TODAY) == "через 5 дней"


def test_format_homework_shows_id_subject_description_and_due() -> None:
    assert format_homework(make_homework(7), TODAY) == (
        "• #7 Физика — Глава 3, задачи 1–5\n"
        "   Срок: 21.12 · осталось 2 дня"
    )


def test_format_homework_keeps_multiline_description_indented() -> None:
    text = format_homework(make_homework(description="Строка 1\nСтрока 2"), TODAY)
    assert "• #1 Физика — Строка 1\n   Строка 2\n   Срок:" in text


def test_format_homework_list() -> None:
    items = [make_homework(1, date(2026, 12, 18)), make_homework(2, TODAY)]
    text = format_homework_list("ТСПД-201", items, TODAY)
    assert text.startswith("📚 Домашние задания — группа ТСПД-201\n\n• #1 Физика")
    assert "Срок: 18.12 · ПРОСРОЧЕНО" in text
    assert "Срок: 19.12 · срок сегодня" in text
    assert text.endswith("Отметить выполненным: /hw_done <id> · удалить: /hw_del <id>")


def test_format_homework_list_is_empty() -> None:
    assert format_homework_list("ТСПД-201", [], TODAY).endswith("Активных заданий нет 🎉")


def test_format_deadlines_marks_overdue_first() -> None:
    items = [make_homework(1, date(2026, 12, 18)), make_homework(2, TODAY), make_homework(3, date(2026, 12, 24))]
    lines = format_deadlines("ТСПД-201", items, TODAY).splitlines()
    assert lines[0] == "⏰ Ближайшие сроки — группа ТСПД-201"
    assert lines[2] == "❗ 18.12 — Физика: Глава 3, задачи 1–5 (ПРОСРОЧЕНО на 1 дн.)"
    assert lines[3] == "• 19.12 — Физика: Глава 3, задачи 1–5 (сегодня)"
    assert lines[4] == "• 24.12 — Физика: Глава 3, задачи 1–5 (через 5 дней)"


def test_format_due_soon() -> None:
    assert format_due_soon([], TODAY) == "📚 Заданий со сроком сегодня и завтра нет."
    text = format_due_soon([make_homework(due=TODAY), make_homework(due=date(2026, 12, 20))], TODAY)
    assert text == (
        "📚 Задания со сроком сегодня и завтра:\n"
        "• Физика — Глава 3, задачи 1–5 (сегодня)\n"
        "• Физика — Глава 3, задачи 1–5 (завтра)"
    )
