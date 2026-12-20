"""Домашние задания: разбор срока, пометки «осталось N дн.» / «ПРОСРОЧЕНО», права доступа."""

from __future__ import annotations

import re
from datetime import date, timedelta

from db.database import Database
from db.models import Group, Homework, User
from db.repository import HomeworkRepository
from services.exceptions import (
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
    expect_found,
)
from services.schedule import format_date
from services.texts import clean_required, one_line

SUBJECT_LIMIT = 100
DESCRIPTION_LIMIT = 1000

# День и месяц — 1–2 цифры, год — 4 цифры; разделитель точка, слэш или дефис
_DUE_DATE_RE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")


def parse_due_date(text: str | None, today: date) -> date:
    """Срок в формате ДД.ММ.ГГГГ → date.

    Поднимает ValidationError с понятным текстом, если формат неверный,
    даты не существует или срок уже прошёл.
    """
    matched = _DUE_DATE_RE.fullmatch((text or "").strip())
    if not matched:
        raise ValidationError(
            "Не понимаю дату. Отправьте срок в формате ДД.ММ.ГГГГ, например 05.03.2027."
        )
    day, month, year = (int(part) for part in matched.groups())
    try:
        due = date(year, month, day)
    except ValueError as e:
        raise ValidationError(
            "Такой даты не существует. Проверьте день и месяц: формат ДД.ММ.ГГГГ."
        ) from e
    if due < today:
        raise ValidationError(
            f"Срок не может быть в прошлом — сегодня {today:%d.%m.%Y}. "
            "Отправьте сегодняшнюю или более позднюю дату."
        )
    return due


def plural_days(number: int) -> str:
    """1 день, 2 дня, 5 дней, 21 день."""
    if number % 100 in (11, 12, 13, 14):  # исключения 11–14 важнее последней цифры
        return "дней"
    if number % 10 == 1:
        return "день"
    if number % 10 in (2, 3, 4):
        return "дня"
    return "дней"


def due_label(due: date, today: date) -> str:
    """Пометка срока для списка заданий: «ПРОСРОЧЕНО», «срок сегодня», «осталось N дн.»."""
    days = (due - today).days
    if days < 0:
        return "ПРОСРОЧЕНО"
    if days == 0:
        return "срок сегодня"
    if days == 1:
        return "срок завтра"
    return f"осталось {days} {plural_days(days)}"


def due_short(due: date, today: date) -> str:
    """Короткая пометка для дедлайнов и напоминаний: «ПРОСРОЧЕНО на 3 дн.», «завтра»."""
    days = (due - today).days
    if days < 0:
        return f"ПРОСРОЧЕНО на {-days} дн."
    if days == 0:
        return "сегодня"
    if days == 1:
        return "завтра"
    return f"через {days} {plural_days(days)}"


def format_homework(homework: Homework, today: date) -> str:
    """Одно задание для списка /hw: предмет, описание, срок с пометкой, id."""
    description = homework.description.replace("\n", "\n   ")
    due = format_date(homework.due_date, today)
    return (
        f"• #{homework.id} {homework.subject} — {description}\n"
        f"   Срок: {due} · {due_label(homework.due_date, today)}"
    )


def format_homework_list(group_name: str, items: list[Homework], today: date) -> str:
    """Список активных заданий группы (/hw)."""
    lines = [f"📚 Домашние задания — группа {group_name}"]
    if not items:
        return "\n".join([*lines, "", "Активных заданий нет 🎉"])
    return "\n".join(
        [
            *lines,
            "",
            *[format_homework(homework, today) for homework in items],
            "",
            "Отметить выполненным: /hw_done <id> · удалить: /hw_del <id>",
        ]
    )


def format_deadlines(group_name: str, items: list[Homework], today: date) -> str:
    """Сроки по возрастанию; просроченные идут первыми и помечены «❗» (/deadlines)."""
    lines = [f"⏰ Ближайшие сроки — группа {group_name}"]
    if not items:
        return "\n".join([*lines, "", "Активных заданий нет 🎉"])
    for homework in items:
        marker = "❗" if homework.due_date < today else "•"
        lines.append(
            f"{marker} {format_date(homework.due_date, today)} — "
            f"{one_line(homework.subject)}: {one_line(homework.description)} "
            f"({due_short(homework.due_date, today)})"
        )
    return "\n".join([lines[0], "", *lines[1:]])


def format_due_soon(items: list[Homework], today: date) -> str:
    """Задания со сроком сегодня/завтра — блок утреннего напоминания."""
    if not items:
        return "📚 Заданий со сроком сегодня и завтра нет."
    lines = [
        f"• {one_line(homework.subject)} — {one_line(homework.description)} "
        f"({due_short(homework.due_date, today)})"
        for homework in items
    ]
    return "\n".join(["📚 Задания со сроком сегодня и завтра:", *lines])


class HomeworkService:
    """Операции с заданиями; проверяет права (автор или администратор)."""

    def __init__(self, db: Database) -> None:
        """Репозиторий домашних заданий поверх общего объекта Database (соединение открывается на каждый вызов)."""
        self.homework = HomeworkRepository(db)

    async def add(self, user: User, subject: str, description: str, due_date: date) -> Homework:
        """Новое задание в группу пользователя; сразу видно всей группе.

        NotFoundError — если группа ещё не выбрана; ValidationError — если предмет
        или описание пустые или длиннее лимита.
        """
        if user.group_id is None:
            raise NotFoundError("Сначала выберите группу — команда /settings.")
        return await self.homework.add(
            user.group_id,
            clean_required(subject, SUBJECT_LIMIT, "Предмет"),
            clean_required(description, DESCRIPTION_LIMIT, "Описание", keep_lines=True),
            due_date,
            user.telegram_id,
        )

    async def list_text(self, group: Group, today: date) -> str:
        """Готовый текст /hw: активные задания группы по возрастанию срока."""
        items = await self.homework.list_active(group.id)
        return format_homework_list(group.name, items, today)

    async def deadlines_text(self, group: Group, today: date) -> str:
        """Готовый текст /deadlines (форматирование и порядок — в format_deadlines)."""
        items = await self.homework.list_active(group.id)
        return format_deadlines(group.name, items, today)

    async def due_soon_text(self, group: Group, today: date) -> str:
        """Активные задания со сроком сегодня или завтра — для напоминания."""
        items = await self.homework.list_active_due(group.id, today, today + timedelta(days=1))
        return format_due_soon(items, today)

    async def mark_done(self, user: User, homework_id: int) -> Homework:
        """Отмечает задание выполненным; разрешено автору и администратору.

        ValidationError — если задание уже отмечено выполненным.
        """
        homework = await self._get_editable(user, homework_id)
        if homework.is_done:
            raise ValidationError(f"Задание #{homework_id} уже отмечено выполненным.")
        updated = await self.homework.mark_done(homework_id)
        return expect_found(updated, f"Задание с id {homework_id} не найдено.")

    async def delete(self, user: User, homework_id: int) -> Homework:
        """Удаляет задание и возвращает его. Разрешено автору и администратору."""
        homework = await self._get_editable(user, homework_id)
        await self.homework.delete(homework_id)
        return homework

    async def _get_editable(self, user: User, homework_id: int) -> Homework:
        """Задание, которое пользователь вправе изменить: своё или любой пользователь с ролью admin."""
        homework = await self.homework.get(homework_id)
        if homework is None:
            raise NotFoundError(
                f"Задание с id {homework_id} не найдено. Список заданий: /hw."
            )
        # created_by NULL — демо-задания или автор удалён (SET NULL): править может только администратор
        if not user.is_admin and homework.created_by != user.telegram_id:
            raise PermissionDeniedError(
                "Это задание добавили не вы: изменить или удалить его может "
                "только автор или администратор."
            )
        return homework
