"""Студент: просмотр расписания (/today, /tomorrow, /week, /date) и настройки (/settings).

Команды объявлены с StateFilter(None): работают только вне диалога, чтобы не перехватить ответ
на шаге диалога («грабли» п. 1). Шаги SettingsForm, наоборот, фильтруются по состоянию.
"""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import parse_hhmm
from db.models import Group, User
from handlers.guards import Registered, WithGroup
from handlers.utils import answer_long, respond, show_group_choice, start_dialog
from keyboards.callbacks import Cb
from keyboards.inline import MONTHS, cancel_kb, days_kb, months_kb, settings_kb, years_kb
from keyboards.reply import Btn
from services import Services
from services.exceptions import ValidationError
from states import SettingsForm

router = Router(name="student")


# -- расписание: сегодня / завтра / неделя -------------------------------------------


@router.message(Command("today"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.TODAY, StateFilter(None), WithGroup())
async def cmd_today(message: Message, group: Group, svc: Services) -> None:
    """Расписание группы на сегодня — команда «/today» или кнопка меню; вне диалога, с группой."""
    today = svc.today()
    await answer_long(message, await svc.schedule.day_text(group, today, today, caption="сегодня"))


@router.message(Command("tomorrow"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.TOMORROW, StateFilter(None), WithGroup())
async def cmd_tomorrow(message: Message, group: Group, svc: Services) -> None:
    """Расписание на завтра — «/tomorrow» или кнопка меню; вне диалога, с выбранной группой."""
    today = svc.today()
    await answer_long(
        message,
        await svc.schedule.day_text(group, today + timedelta(days=1), today, caption="завтра"),
    )


@router.message(Command("week"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.WEEK, StateFilter(None), WithGroup())
async def cmd_week(message: Message, group: Group, svc: Services) -> None:
    """Расписание на учебную неделю — «/week» или кнопка меню; вне диалога, с выбранной группой."""
    await answer_long(message, await svc.schedule.week_text(group, svc.today()))


# -- расписание на дату: inline-календарь год → месяц → день --------------------------


@router.message(Command("date"), StateFilter(None), WithGroup())
@router.message(F.text == Btn.DATE, StateFilter(None), WithGroup())
async def cmd_date(message: Message, state: FSMContext, svc: Services) -> None:
    """Открывает календарь («/date» или кнопка меню): сначала выбор года.

    Вне диалога; группу требуем сразу, по спецификации /date («группа выбрана»), — иначе
    пользователь без группы прошёл бы весь календарь и получил отказ лишь при выборе дня.
    """
    await state.clear()
    await message.answer("Выберите год:", reply_markup=years_kb(svc.today()))


@router.callback_query(F.data == Cb.DATE_HOME)
async def cal_home(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """«◀️ Назад» из выбора месяца к выбору года.

    В отличие от остальных кнопок календаря, сбрасывает FSM — может прервать диалог, начатый
    после открытия этого календаря: хендлер без StateFilter срабатывает и во время диалога.
    """
    await state.clear()
    await callback.answer()
    await respond(callback, "Выберите год:", years_kb(svc.today()))


@router.callback_query(F.data.startswith(Cb.YEAR))
async def cal_year(callback: CallbackQuery, svc: Services) -> None:
    """Выбран год — показывает месяцы этого года."""
    await callback.answer()
    year = int(callback.data.removeprefix(Cb.YEAR))
    await respond(callback, f"Выберите месяц ({year}):", months_kb(year))


@router.callback_query(F.data.startswith(Cb.MONTH))
async def cal_month(callback: CallbackQuery, svc: Services) -> None:
    """Выбран месяц — показывает сетку дней."""
    await callback.answer()
    _, year, month = callback.data.split("_")
    title = f"Выберите день: {MONTHS[int(month) - 1]} {year}"
    await respond(callback, title, days_kb(int(year), int(month), svc.today()))


@router.callback_query(F.data == Cb.DATE_NOOP)
async def cal_empty_cell(callback: CallbackQuery) -> None:
    """Пустая клетка сетки дней — просто снимаем «часики» с кнопки."""
    await callback.answer()


@router.callback_query(F.data.startswith(Cb.DAY), WithGroup())
async def cal_day(callback: CallbackQuery, group: Group, svc: Services) -> None:
    """Расписание на выбранный день календаря.

    Состояние FSM не трогаем: нажатие на день (даже старого календаря) не прерывает текущий
    диалог («грабли» п. 14).
    """
    _, year, month, day = callback.data.split("_")
    await callback.answer()
    await answer_long(
        callback, await svc.schedule.day_text(group, date(int(year), int(month), int(day)), svc.today())
    )


# -- настройки: группа и напоминания --------------------------------------------------


async def settings_text(user: User, svc: Services) -> str:
    """Текст экрана настроек: группа, напоминания и их время, Telegram ID.

    Группа перечитывается из БД: если её удалили, показываем «не выбрана».
    """
    group = None
    if user.group_id is not None:
        group = await svc.schedule.groups.get_by_id(user.group_id)
    reminders = "включены" if user.reminders_enabled else "выключены"
    return (
        "⚙️ Настройки\n\n"
        f"👥 Группа: {group.name if group else 'не выбрана'}\n"
        f"🔔 Напоминания: {reminders}\n"
        f"⏰ Время напоминания: {user.reminder_time} (часовой пояс {svc.settings.timezone.key})\n\n"
        f"Ваш Telegram ID: {user.telegram_id}"
    )


@router.message(Command("settings"), StateFilter(None), Registered())
@router.message(F.text == Btn.SETTINGS, StateFilter(None), Registered())
async def cmd_settings(message: Message, state: FSMContext, user: User, svc: Services) -> None:
    """Экран настроек («/settings» или кнопка меню); вне диалога.

    Registered() вместо WithGroup: настройки доступны и без группы — здесь её можно выбрать.
    """
    await state.clear()
    await message.answer(await settings_text(user, svc), reply_markup=settings_kb(user))


@router.callback_query(F.data == Cb.SETTINGS_GROUP, Registered())
async def settings_group(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Кнопка «Сменить группу» в настройках — показывает список групп на выбор."""
    await state.clear()
    await show_group_choice(callback, svc)


@router.callback_query(F.data == Cb.SETTINGS_TOGGLE, Registered())
async def settings_toggle(callback: CallbackQuery, user: User, svc: Services) -> None:
    """Переключатель напоминаний: включает или выключает их и сразу пересобирает cron-задание."""
    me = await svc.users.toggle_reminders(user)
    await svc.reminders.sync_user(me.telegram_id)  # включили — создать задание, выключили — удалить
    await callback.answer()
    await respond(callback, await settings_text(me, svc), settings_kb(me))


@router.callback_query(F.data == Cb.SETTINGS_TIME, Registered())
async def settings_time(callback: CallbackQuery, state: FSMContext) -> None:
    """Кнопка «Изменить время напоминания» — начинает диалог ввода времени.

    Достаточно Registered(): настройки доступны и без выбранной группы.
    """
    await start_dialog(state, SettingsForm.reminder_time)
    await callback.answer()
    await respond(callback, "⏰ Во сколько напоминать? Отправьте время в формате ЧЧ:ММ:", cancel_kb())


@router.message(SettingsForm.reminder_time, Registered())
async def settings_time_input(message: Message, state: FSMContext, user: User, svc: Services) -> None:
    """Шаг диалога SettingsForm.reminder_time: сохраняет время напоминания и закрывает диалог.

    Неверный формат — ValidationError: on_bot_error покажет подсказку, состояние не изменится,
    бот останется на этом же шаге.
    """
    try:
        hour, minute = parse_hhmm(message.text or "")
    except ValueError as e:
        raise ValidationError(
            "Не понимаю время. Отправьте его в формате ЧЧ:ММ, например 07:30."
        ) from e
    me = await svc.users.set_reminder_time(user.telegram_id, f"{hour:02d}:{minute:02d}")
    await svc.reminders.sync_user(me.telegram_id)
    await state.clear()
    note = "" if me.reminders_enabled else "\n⚠️ Напоминания сейчас выключены — включите их здесь же."
    await message.answer(
        f"✅ Напоминание будет приходить в {me.reminder_time}.{note}\n\n{await settings_text(me, svc)}",
        reply_markup=settings_kb(me),
    )
