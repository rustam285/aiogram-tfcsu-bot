"""Демо-данные: группы ТСПД-201 и ТСПД-202, расписание ТСПД-201 на обе недели, домашние задания.

Расписание ТСПД-201 перенято из словаря `week_schedule` предыдущего бота
(Tg-бот расписания (aiogram)/bot.py): неделя I → week_number = 1, неделя II → 2.

Запуск вручную (из папки проекта):
    python -m db.seed            — создать демо-данные, если база пуста
    python -m db.seed --reset    — удалить ВСЕ данные и создать демо-данные заново
При старте бота seed выполняется автоматически, если в базе нет ни одной группы.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import date, datetime, timedelta

from config import read_db_path, read_timezone

from .database import Database
from .repository import GroupRepository, HomeworkRepository, LessonRepository

# (день недели 1–7, неделя 1/2/None=обе, номер пары, предмет, тип, аудитория, преподаватель)
LessonSeed = tuple[int, int | None, int, str, str | None, str | None, str | None]

DEMO_LESSONS: dict[str, list[LessonSeed]] = {
    "ТСПД-201": [
        # --- неделя I (нечётная) ---
        (1, 1, 3, "Интернет-технологии", "лекция", "215", None),
        (1, 1, 4, "Дифференциальные и разностные уравнения", "пз", "214", None),
        (1, 1, 5, "Операционные системы", "лекция", "213", None),
        (2, 1, 1, "Прикладная физическая культура", "пз", "106", None),
        (2, 1, 2, "Иностранный язык", "пз", "209", None),
        (2, 1, 3, "Дифференциальные и разностные уравнения", "пз", "214", None),
        (2, 1, 4, "Введение в анализ информационных технологий", "лекция", "214", None),
        (3, 1, 1, "Философия", "лекция", "6", None),
        (3, 1, 2, "Гибкое управление проектами", "лекция", "215", None),
        (3, 1, 3, "Учебная практика", None, "216", None),
        (4, 1, 4, "Интеллектуальные системы", "пз", "215", None),
        (4, 1, 5, "Введение в анализ информационных технологий", "пз", "213", None),
        (5, 1, 1, "Операционные системы", "пз", "213", None),
        (5, 1, 2, "Интернет-технологии", "пз", "215", None),
        # --- неделя II (чётная) ---
        (1, 2, 1, "Математическая логика и теория алгоритмов", "лекция", "209", None),
        (1, 2, 2, "Математическая логика и теория алгоритмов", "лекция", "209", None),
        (1, 2, 3, "Математическая логика и теория алгоритмов", "пз", "209", None),
        (2, 2, 1, "Иностранный язык", "пз", "208", None),
        (2, 2, 2, "Дифференциальные и разностные уравнения", "пз", "214", None),
        (2, 2, 3, "Операционные системы", "лекция", "213", None),
        (3, 2, 1, "Прикладная физическая культура", "пз", "106", None),
        (3, 2, 2, "Интернет-технологии", "пз", "215", None),
        (3, 2, 3, "Дифференциальные и разностные уравнения", "лекция", "214", None),
        (3, 2, 4, "Учебная практика", None, "216", None),
        (4, 2, 3, "Введение в анализ информационных технологий", "лекция", "214", None),
        (4, 2, 4, "Гибкое управление проектами", "лекция", "215", None),
        (5, 2, 1, "Философия", "лекция", "209", None),
        (5, 2, 2, "Интеллектуальные системы", "лекция", "215", None),
    ],
    # Небольшое расписание для второй группы — чтобы наглядно сравнивать группы;
    # последние две пары идут на обеих неделях (week_number = NULL).
    "ТСПД-202": [
        (1, 1, 1, "Высшая математика", "лекция", "301", "Иванова Т. П."),
        (1, 1, 2, "Высшая математика", "пз", "301", "Иванова Т. П."),
        (2, 1, 3, "Программирование", "лб", "304", None),
        (3, 2, 1, "Физика", "лекция", "12", None),
        (3, 2, 2, "Физика", "лб", "12", None),
        (4, 2, 3, "Программирование", "лекция", "302", "Петров А. С."),
        (5, None, 4, "История", "лекция", "215", None),
        (5, None, 5, "Физическая культура", "пз", "Спортзал", None),
    ],
}

# (сдвиг срока в днях от сегодняшнего дня, предмет, описание)
HomeworkSeed = tuple[int, str, str]

DEMO_HOMEWORK: dict[str, list[HomeworkSeed]] = {
    "ТСПД-201": [
        (-1, "Математическая логика и теория алгоритмов", "Конспект: нормальные алгоритмы Маркова"),
        (0, "Операционные системы", "Подготовиться к тесту по процессам и потокам"),
        (2, "Интернет-технологии", "Прочитать лекцию 5 и составить 5 вопросов"),
        (5, "Дифференциальные и разностные уравнения", "Решить задачи 12–18 из задачника"),
    ],
    "ТСПД-202": [
        (2, "Программирование", "Оформить отчёт по лабораторной работе 3"),
    ],
}


async def seed_if_empty(db: Database, today: date) -> bool:
    """Создаёт демо-данные, если в базе нет ни одной группы. Возвращает True, если создала."""
    groups = GroupRepository(db)
    if await groups.get_all():
        return False

    lessons = LessonRepository(db)
    homework = HomeworkRepository(db)
    for name, rows in DEMO_LESSONS.items():
        group = await groups.create(name)
        for weekday, week, pair, subject, lesson_type, room, teacher in rows:
            await lessons.add(
                group.id,
                weekday=weekday,
                week_number=week,
                pair_number=pair,
                subject=subject,
                lesson_type=lesson_type,
                room=room,
                teacher=teacher,
            )
        for shift, subject, description in DEMO_HOMEWORK.get(name, ()):
            await homework.add(group.id, subject, description, today + timedelta(days=shift), None)
    return True


async def _wipe(db: Database) -> None:
    async with db.connect() as conn:
        for table in ("homework", "lessons", "users", "groups"):
            await conn.execute(f"DELETE FROM {table}")
        await conn.commit()


async def _run(reset: bool) -> bool:
    db = Database(read_db_path())
    today = datetime.now(read_timezone()).date()
    await db.init_schema()
    if reset:
        await _wipe(db)
    return await seed_if_empty(db, today)


def main() -> int:
    parser = argparse.ArgumentParser(description="Демо-данные бота «Расписание ЧелГУ»")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="удалить все данные (группы, пары, ДЗ, пользователей) и создать демо-данные заново",
    )
    args = parser.parse_args()
    created = asyncio.run(_run(args.reset))
    print("Демо-данные созданы." if created else "База не пуста — демо-данные уже есть, ничего не изменено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
