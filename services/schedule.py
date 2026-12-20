"""Расписание: времена пар, чётность недели, форматирование и выборка пар на день/неделю."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from db.database import Database
from db.models import Group, Lesson
from db.repository import GroupRepository, LessonRepository

# Время пары выводится по её номеру и в БД не хранится
PAIR_TIMES: dict[int, str] = {
    1: "08:00–09:30",
    2: "09:40–11:10",
    3: "11:20–12:50",
    4: "13:15–14:45",
    5: "15:00–16:30",
    6: "16:40–18:10",
    7: "18:20–19:50",
    8: "19:55–21:25",
}

WEEKDAY_NAMES: dict[int, str] = {
    1: "понедельник",
    2: "вторник",
    3: "среда",
    4: "четверг",
    5: "пятница",
    6: "суббота",
    7: "воскресенье",
}
WEEKDAY_SHORT: dict[int, str] = {1: "пн", 2: "вт", 3: "ср", 4: "чт", 5: "пт", 6: "сб", 7: "вс"}

# Как можно написать день недели текстом (кроме кнопок)
WEEKDAY_ALIASES: dict[str, int] = {
    "пн": 1, "пон": 1, "понедельник": 1,
    "вт": 2, "вторник": 2,
    "ср": 3, "среда": 3,
    "чт": 4, "чет": 4, "четверг": 4,
    "пт": 5, "пят": 5, "пятница": 5,
    "сб": 6, "суб": 6, "суббота": 6,
    "вс": 7, "воскресенье": 7,
}

# Возможные типы пар: значения совпадают с выбором в диалоге пары, но сама константа в коде не используется
LESSON_TYPES: tuple[str, ...] = ("лекция", "пз", "лб")

WEEK_LABELS: dict[int, str] = {
    1: "1-я неделя (нечётная)",
    2: "2-я неделя (чётная)",
}


def academic_year_start(day: date) -> date:
    """1 сентября учебного года, к которому относится день.

    Для января–августа это сентябрь предыдущего года; если 1 сентября выпало
    на субботу или воскресенье, начало переносится на ближайший понедельник.
    """
    start = date(day.year - 1 if day.month <= 8 else day.year, 9, 1)
    while start.isoweekday() in (6, 7):  # выходной → понедельник
        start += timedelta(days=1)
    return start


def week_number(day: date) -> int:
    """Номер учебной недели: 1 — нечётная (первая), 2 — чётная (вторая).

    Формула как на сайте расписания:
    ((ISO-неделя дня − ISO-неделя начала учебного года) % 2) + 1.
    В ISO-год с 53 неделями (2026/27, 2032/33) последняя неделя декабря и первая
    января получают одинаковый номер — бот намеренно ведёт себя как сайт
    расписания (тест test_iso_week_53_quirk_is_kept_as_on_the_site).
    """
    return (day.isocalendar().week - academic_year_start(day).isocalendar().week) % 2 + 1


def week_label(number: int) -> str:
    """Подпись учебной недели: «1-я неделя (нечётная)» или «2-я неделя (чётная)»."""
    return WEEK_LABELS[number]


def week_days(day: date) -> list[date]:
    """Дни учебной недели (пн–сб), в которую попадает день."""
    monday = day - timedelta(days=day.weekday())
    return [monday + timedelta(days=offset) for offset in range(6)]


def lessons_for(lessons: Iterable[Lesson], weekday: int, week: int) -> list[Lesson]:
    """Пары дня: подходящие по дню недели и по чётности (NULL — на обеих неделях)."""
    return sorted(
        (
            lesson
            for lesson in lessons
            if lesson.weekday == weekday
            and (lesson.week_number is None or lesson.week_number == week)
        ),
        # NULL («на обеих неделях») — первым среди пар с одинаковым номером
        key=lambda lesson: (lesson.pair_number, lesson.week_number or 0),
    )


def format_date(day: date, today: date | None = None) -> str:
    """«19.12»; если год отличается от текущего — «02.01.2027»."""
    if today is not None and day.year != today.year:
        return day.strftime("%d.%m.%Y")
    return day.strftime("%d.%m")


def day_header(day: date, week: int, today: date | None = None, caption: str = "") -> str:
    """Заголовок дня: «📅 Расписание на сегодня, 19.12 (суббота) · 1-я неделя (нечётная)»."""
    when = f"на {caption}, {format_date(day, today)}" if caption else f"на {format_date(day, today)}"
    return f"📅 Расписание {when} ({WEEKDAY_NAMES[day.isoweekday()]}) · {week_label(week)}"


def format_lesson(lesson: Lesson) -> str:
    """Одна пара: номер, время, предмет (тип), аудитория, преподаватель."""
    text = lesson.subject
    if lesson.lesson_type:
        text += f" ({lesson.lesson_type})"
    if lesson.room:
        text += f", ауд. {lesson.room}"
    if lesson.teacher:
        text += f", преп. {lesson.teacher}"
    return f"{lesson.pair_number}. {PAIR_TIMES[lesson.pair_number]} — {text}"


def format_day(
    group_name: str,
    day: date,
    week: int,
    lessons: Iterable[Lesson],
    today: date | None = None,
    caption: str = "",
) -> str:
    """Расписание на один день; без пар — «Занятий нет»."""
    lines = [day_header(day, week, today, caption), f"Группа: {group_name}", ""]
    lines += [format_lesson(lesson) for lesson in lessons] or ["Занятий нет"]
    return "\n".join(lines)


def format_week(
    group_name: str,
    days: list[tuple[date, list[Lesson]]],
    week: int,
    today: date | None = None,
) -> str:
    """Расписание на неделю: заголовок и блоки дней по порядку."""
    first, last = days[0][0], days[-1][0]
    lines = [
        f"🗓 Расписание группы {group_name}",
        f"Неделя {format_date(first, today)}–{format_date(last, today)} · {week_label(week)}",
    ]
    for day, lessons in days:
        weekday = WEEKDAY_NAMES[day.isoweekday()]
        lines += ["", f"📆 {weekday.capitalize()}, {format_date(day, today)}"]
        lines += [format_lesson(lesson) for lesson in lessons] or ["Занятий нет"]
    return "\n".join(lines)


class ScheduleService:
    """Готовые тексты расписания для хендлеров и напоминаний."""

    def __init__(self, db: Database) -> None:
        """Репозитории групп и пар поверх общего объекта Database (соединение открывается на каждый вызов)."""
        self.groups = GroupRepository(db)
        self.lessons = LessonRepository(db)

    async def day_text(
        self, group: Group, day: date, today: date, caption: str = ""
    ) -> str:
        """Расписание группы на день с учётом чётности недели."""
        week = week_number(day)
        lessons = await self.lessons.list_for_day(group.id, day.isoweekday(), week)
        return format_day(group.name, day, week, lessons, today, caption)

    async def week_text(self, group: Group, today: date) -> str:
        """Расписание группы на текущую учебную неделю (пн–сб).

        Воскресенье добавляется, только если на эту неделю есть пара в воскресенье.
        """
        week = week_number(today)
        rows = await self.lessons.list_for_group(group.id)
        days = [(day, lessons_for(rows, day.isoweekday(), week)) for day in week_days(today)]
        sunday = today + timedelta(days=6 - today.weekday())
        sunday_lessons = lessons_for(rows, 7, week)
        if sunday_lessons:
            days.append((sunday, sunday_lessons))
        return format_week(group.name, days, week, today)
