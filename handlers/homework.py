"""Домашние задания: /hw, /hw_add (FSM-диалог), /hw_done, /hw_del, /deadlines.

Команды объявлены с StateFilter(None): работают только вне диалога, чтобы не перехватить ответ
на шаге диалога («грабли» п. 1). Шаги HwForm, наоборот, фильтруются по состоянию.
"""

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
    # isdigit пропускает не-ASCII цифры, а int() на части из них (надстрочные, вроде «²») падает
    # с ValueError, поэтому дополнительно требуем isascii.
    if not (value.isascii() and value.isdigit()) or int(value) <= 0:
        raise ValidationError("Нужно указать номер задания: например, /hw_done 3. Список заданий: /hw.")
    return int(value)


@router.message(Command("hw"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.HW, StateFilter(None), WithGroup())
async def cmd_hw(message: Message, group: Group, svc: Services) -> None:
    """Активные задания группы («/hw» или кнопка меню); вне диалога, с выбранной группой."""
    await answer_long(message, await svc.homework.list_text(group, svc.today()))


@router.message(Command("deadlines"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.DEADLINES, StateFilter(None), WithGroup())
async def cmd_deadlines(message: Message, group: Group, svc: Services) -> None:
    """Ближайшие сроки («/deadlines» или кнопка меню); вне диалога, с выбранной группой."""
    await answer_long(message, await svc.homework.deadlines_text(group, svc.today()))


@router.message(Command("hw_done"), StateFilter(None), WithGroup())
async def cmd_hw_done(
    message: Message, command: CommandObject, user: User, svc: Services
) -> None:
    """Отмечает задание выполненным (/hw_done <id>); право проверяет сервис — автор или администратор.

    Номер не указан или неверный — ValidationError с подсказкой; вне диалога, с выбранной группой.
    """
    homework = await svc.homework.mark_done(user, _homework_id(command.args))
    await message.answer(f"✅ Задание #{homework.id} «{one_line(homework.subject)}» отмечено выполненным.")


@router.message(Command("hw_del"), StateFilter(None), WithGroup())
async def cmd_hw_del(
    message: Message, command: CommandObject, user: User, svc: Services
) -> None:
    """Удаляет задание (/hw_del <id>); право проверяет сервис — автор или администратор.

    Номер не указан или неверный — ValidationError с подсказкой; вне диалога, с выбранной группой.
    """
    homework = await svc.homework.delete(user, _homework_id(command.args))
    await message.answer(f"🗑 Задание #{homework.id} «{one_line(homework.subject)}» удалено.")


# -- добавление задания: предмет → описание → срок -------------------------------------


@router.message(Command("hw_add"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.HW_ADD, StateFilter(None), WithGroup())
async def cmd_hw_add(message: Message, state: FSMContext, group: Group) -> None:
    """Начинает диалог добавления задания («/hw_add» или кнопка меню): первый шаг — предмет.

    Вне диалога и с выбранной группой; дальнейшие шаги проверяют только Registered (см. hw_subject).
    """
    await start_dialog(state, HwForm.subject)
    await message.answer(
        f"➕ Новое задание для группы {group.name} — его увидит вся группа.\n\n"
        "Шаг 1 из 3 — предмет:",
        reply_markup=cancel_kb(),
    )


@router.message(HwForm.subject, Registered())
async def hw_subject(message: Message, state: FSMContext) -> None:
    """Шаг HwForm.subject: сохраняет предмет и переходит к описанию.

    Registered вместо WithGroup: группа проверена при /hw_add, а диалог не переживает перезапуск
    (MemoryStorage, «грабли» п. 12) — значит, начат он был только при выбранной группе.
    """
    subject = clean_required(message.text, SUBJECT_LIMIT, "Предмет")
    await state.update_data(subject=subject)
    await state.set_state(HwForm.description)
    await message.answer("Шаг 2 из 3 — описание задания:", reply_markup=cancel_kb())


@router.message(HwForm.description, Registered())
async def hw_description(message: Message, state: FSMContext) -> None:
    """Шаг HwForm.description: сохраняет описание и переходит к сроку.

    Описание, в отличие от предмета, многострочное (keep_lines=True).
    """
    description = clean_required(
        message.text, DESCRIPTION_LIMIT, "Описание", keep_lines=True
    )
    await state.update_data(description=description)
    await state.set_state(HwForm.due_date)
    await message.answer("Шаг 3 из 3 — срок сдачи в формате ДД.ММ.ГГГГ:", reply_markup=cancel_kb())


@router.message(HwForm.due_date, Registered())
async def hw_due_date(message: Message, state: FSMContext, user: User, svc: Services) -> None:
    """Шаг HwForm.due_date: сохраняет задание целиком и завершает диалог.

    Срок в прошлом или неверный формат — бот объясняет ошибку и ждёт новую дату на этом же шаге.
    """
    form = await state.get_data()
    # ValidationError уйдёт в on_bot_error: бот покажет подсказку, состояние не тронет —
    # останемся на шаге due_date и дождёмся новой даты.
    due = parse_due_date(message.text, svc.today())
    homework = await svc.homework.add(user, form["subject"], form["description"], due)
    await state.clear()
    await message.answer(
        f"✅ Задание добавлено — теперь его видит вся группа:\n\n{format_homework(homework, svc.today())}"
    )
