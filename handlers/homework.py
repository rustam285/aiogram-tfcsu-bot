"""Домашние задания: /hw, /hw_add (FSM-диалог), /hw_done, /hw_del, /deadlines."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from db.models import Group, User
from handlers.guards import Registered, WithGroup
from handlers.utils import answer_long, start_dialog
from keyboards.inline import cancel_kb
from keyboards.reply import Btn
from services import Services
from services.exceptions import ValidationError
from services.homework import DESCRIPTION_LIMIT, SUBJECT_LIMIT, format_homework, parse_due_date
from services.texts import clean_required, one_line
from states import HwForm

router = Router(name="homework")


def _homework_id(args: str | None) -> int:
    """Аргумент команды /hw_done и /hw_del — целое положительное число."""
    value = (args or "").strip()
    if not (value.isascii() and value.isdigit()) or int(value) <= 0:
        raise ValidationError("Нужно указать номер задания: например, /hw_done 3. Список заданий: /hw.")
    return int(value)


@router.message(Command("hw"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.HW, StateFilter(None), WithGroup())
async def cmd_hw(message: Message, group: Group, svc: Services) -> None:
    await answer_long(message, await svc.homework.list_text(group, svc.today()))


@router.message(Command("deadlines"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.DEADLINES, StateFilter(None), WithGroup())
async def cmd_deadlines(message: Message, group: Group, svc: Services) -> None:
    await answer_long(message, await svc.homework.deadlines_text(group, svc.today()))


@router.message(Command("hw_done"), StateFilter(None), WithGroup())
async def cmd_hw_done(
    message: Message, command: CommandObject, user: User, svc: Services
) -> None:
    homework = await svc.homework.mark_done(user, _homework_id(command.args))
    await message.answer(f"✅ Задание #{homework.id} «{one_line(homework.subject)}» отмечено выполненным.")


@router.message(Command("hw_del"), StateFilter(None), WithGroup())
async def cmd_hw_del(
    message: Message, command: CommandObject, user: User, svc: Services
) -> None:
    homework = await svc.homework.delete(user, _homework_id(command.args))
    await message.answer(f"🗑 Задание #{homework.id} «{one_line(homework.subject)}» удалено.")


# -- добавление задания: предмет → описание → срок -------------------------------------


@router.message(Command("hw_add"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.HW_ADD, StateFilter(None), WithGroup())
async def cmd_hw_add(message: Message, state: FSMContext, group: Group) -> None:
    await start_dialog(state, HwForm.subject)
    await message.answer(
        f"➕ Новое задание для группы {group.name} — его увидит вся группа.\n\n"
        "Шаг 1 из 3 — предмет:",
        reply_markup=cancel_kb(),
    )


@router.message(HwForm.subject, Registered())
async def hw_subject(message: Message, state: FSMContext) -> None:
    subject = clean_required(message.text, SUBJECT_LIMIT, "Предмет")
    await state.update_data(subject=subject)
    await state.set_state(HwForm.description)
    await message.answer("Шаг 2 из 3 — описание задания:", reply_markup=cancel_kb())


@router.message(HwForm.description, Registered())
async def hw_description(message: Message, state: FSMContext) -> None:
    description = clean_required(
        message.text, DESCRIPTION_LIMIT, "Описание", keep_lines=True
    )
    await state.update_data(description=description)
    await state.set_state(HwForm.due_date)
    await message.answer("Шаг 3 из 3 — срок сдачи в формате ДД.ММ.ГГГГ:", reply_markup=cancel_kb())


@router.message(HwForm.due_date, Registered())
async def hw_due_date(message: Message, state: FSMContext, user: User, svc: Services) -> None:
    """Срок в прошлом или неверный формат — бот объясняет ошибку и ждёт новую дату."""
    form = await state.get_data()
    due = parse_due_date(message.text, svc.today())  # ValidationError → повторный запрос
    homework = await svc.homework.add(user, form["subject"], form["description"], due)
    await state.clear()
    await message.answer(
        f"✅ Задание добавлено — теперь его видит вся группа:\n\n{format_homework(homework, svc.today())}"
    )
