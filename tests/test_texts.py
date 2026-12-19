"""Разбивка длинных сообщений (п. 24 ТЗ) и нормализация пользовательского ввода."""

import random

import pytest

from services.exceptions import ValidationError
from services.texts import MESSAGE_LIMIT, clean_optional, clean_required, one_line, split_message


def test_short_message_is_not_split() -> None:
    assert split_message("Привет") == ["Привет"]
    assert split_message("") == [""]


def test_message_at_limit_is_not_split() -> None:
    text = "a" * MESSAGE_LIMIT
    assert split_message(text) == [text]


def test_long_message_is_split_along_lines() -> None:
    lines = [f"Строка номер {number:03d} — расписание на день" for number in range(400)]
    text = "\n".join(lines)
    parts = split_message(text)
    assert len(parts) > 1
    assert all(len(part) <= MESSAGE_LIMIT for part in parts)
    assert "\n".join(parts) == text  # ничего не потеряно и не добавлено
    assert all(not part.startswith("\n") for part in parts)


def test_week_schedule_fits_limit_rules() -> None:
    """Реальный размер: расписание ТСПД-201 на неделю должно уходить одним сообщением."""
    day = "\n".join(f"{pair}. 08:00–09:30 — Дифференциальные и разностные уравнения (пз), ауд. 214" for pair in range(1, 9))
    week = "\n\n".join(f"📆 Понедельник, 21.12\n{day}" for _ in range(6))
    assert len(week) < MESSAGE_LIMIT
    assert len(split_message(week)) == 1


def test_huge_single_line_is_cut_into_chunks() -> None:
    parts = split_message("x" * (MESSAGE_LIMIT * 2 + 10))
    assert [len(part) for part in parts] == [MESSAGE_LIMIT, MESSAGE_LIMIT, 10]


def test_trailing_newline_is_preserved() -> None:
    text = "ab" * 2000 + "\n"
    parts = split_message(text, limit=4000)
    assert "\n".join(parts) == text
    assert parts[-1] == ""


def test_parts_reassemble_into_the_original_text() -> None:
    """Случайные тексты без аномально длинных строк: части не длиннее лимита и складываются обратно."""
    rng = random.Random(0)
    alphabet = "абвгдежзийклмнопрстуфхцчшщъыьэюя ,.—"
    for _ in range(200):
        limit = rng.randint(200, 1500)
        text = "\n".join(
            "".join(rng.choices(alphabet, k=rng.randint(0, 90))) for _ in range(rng.randint(0, 120))
        )
        parts = split_message(text, limit=limit)
        assert all(len(part) <= limit for part in parts)
        assert "\n".join(parts) == text


def test_only_newlines_are_split_without_loss() -> None:
    text = "\n" * 9000
    parts = split_message(text, limit=4000)
    assert all(len(part) <= 4000 for part in parts)
    assert "\n".join(parts) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [("  Физика  ", "Физика"), ("Математика   и   логика", "Математика и логика"), ("\nФизика\n", "Физика")],
)
def test_clean_required(text: str, expected: str) -> None:
    assert clean_required(text, 50, "Предмет") == expected


@pytest.mark.parametrize("text", [None, "", "   ", "\n"])
def test_clean_required_rejects_empty(text: str | None) -> None:
    with pytest.raises(ValidationError, match="Предмет не может быть пустым"):
        clean_required(text, 50, "Предмет")


def test_clean_required_rejects_too_long() -> None:
    with pytest.raises(ValidationError, match="не больше 5 символов"):
        clean_required("123456", 5, "Предмет")


def test_clean_required_keeps_line_breaks_for_descriptions() -> None:
    assert clean_required("  Строка 1\n  Строка 2  ", 50, "Описание", keep_lines=True) == "Строка 1\n  Строка 2"


def test_clean_optional() -> None:
    assert clean_optional(None, 10, "Аудитория") is None
    assert clean_optional("   ", 10, "Аудитория") is None
    assert clean_optional(" 214 ", 10, "Аудитория") == "214"
    with pytest.raises(ValidationError, match="Аудитория слишком длинное"):
        clean_optional("12345678901", 10, "Аудитория")


def test_one_line() -> None:
    assert one_line("Глава 3,\n  задачи 1–5 ") == "Глава 3, задачи 1–5"
