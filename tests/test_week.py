"""Чётность учебной недели (п. 8 ТЗ): формула совпадает с сайтом расписания."""

from datetime import date, timedelta

import pytest

from services.schedule import academic_year_start, week_days, week_label, week_number


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2025, 9, 1), 1),  # 1 сентября 2025 — понедельник: первая (нечётная) неделя
        (date(2025, 9, 7), 1),  # воскресенье той же недели
        (date(2025, 9, 8), 2),  # следующая неделя — вторая (чётная)
        (date(2025, 9, 15), 1),
        (date(2025, 12, 29), 2),  # ISO-неделя 1 нового года продолжает учебный год
        (date(2026, 1, 5), 1),
        (date(2026, 8, 31), 1),  # январь–август: учебный год начался в сентябре 2025
        (date(2026, 9, 1), 1),  # новый учебный год: 1 сентября 2026 — вторник
        (date(2026, 9, 7), 2),
        (date(2026, 12, 19), 2),  # суббота ISO-недели 51
        (date(2026, 12, 21), 1),
    ],
)
def test_week_number(day: date, expected: int) -> None:
    assert week_number(day) == expected


@pytest.mark.parametrize(
    ("day", "start"),
    [
        (date(2025, 10, 1), date(2025, 9, 1)),
        (date(2026, 3, 1), date(2025, 9, 1)),  # январь–август → сентябрь предыдущего года
        (date(2028, 10, 1), date(2028, 9, 1)),  # 1 сентября — пятница, перенос не нужен
        (date(2029, 10, 1), date(2029, 9, 3)),  # 1 сентября — суббота → ближайший понедельник
        (date(2030, 10, 1), date(2030, 9, 2)),  # 1 сентября — воскресенье → понедельник
    ],
)
def test_academic_year_start(day: date, start: date) -> None:
    assert academic_year_start(day) == start


def test_weeks_alternate_every_seven_days() -> None:
    day = date(2025, 9, 1)
    while day < date(2026, 8, 31):
        assert week_number(day) != week_number(day + timedelta(days=7))
        day += timedelta(days=7)


def test_week_number_is_pure_alternation_in_a_52_week_year() -> None:
    """Независимая проверка: в учебном году без 53-й ISO-недели формула даёт чередование по понедельникам."""
    day = date(2025, 9, 1)
    while day < date(2026, 9, 1):
        monday = day - timedelta(days=day.weekday())
        assert week_number(day) == (monday - academic_year_start(day)).days // 7 % 2 + 1
        day += timedelta(days=1)


def test_iso_week_53_quirk_is_kept_as_on_the_site() -> None:
    """Особенность формулы сайта: в учебном году с 53-й ISO-неделей (2026/27) последняя неделя
    декабря и первая неделя января получают одинаковый номер. Бот повторяет сайт намеренно."""
    assert week_number(date(2026, 12, 28)) == 2
    assert week_number(date(2027, 1, 4)) == 2


def test_week_days_is_monday_to_saturday() -> None:
    assert week_days(date(2026, 12, 19)) == [date(2026, 12, 14) + timedelta(days=offset) for offset in range(6)]
    assert week_days(date(2026, 12, 23))[0] == date(2026, 12, 21)  # среда → понедельник той же недели


def test_week_label() -> None:
    assert week_label(1) == "1-я неделя (нечётная)"
    assert week_label(2) == "2-я неделя (чётная)"
