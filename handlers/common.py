"""Общие хендлеры: /start, /help, /cancel, выбор группы и подсказка для неправильных команд.

Два роутера:
* system_router — /help и /cancel работают на любом шаге диалога, поэтому подключается первым;
* router — /start, выбор группы и fallback; подключается ПОСЛЕДНИМ, чтобы fallback
  (п. 23 ТЗ: обработка неправильных команд) срабатывал только если никто другой не ответил.

Все команды, кроме /help и /cancel, объявлены с StateFilter(None) («грабли» п. 1: без фильтра
хендлер срабатывал бы в любом состоянии FSM и перехватывал бы ответ на шаге диалога).
"""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from db.models import User
from handlers.utils import NOT_REGISTERED, Event, answer_long, chat_id, notify, respond, show_group_choice
from keyboards.callbacks import Cb, payload
from keyboards.reply import main_menu
from services import Services

system_router = Router(name="system")
router = Router(name="common")


def commands_text(is_admin: bool) -> str:
    """Список команд — для /help и для подсказки на неправильный ввод."""
    lines = [
        "📅 /today — расписание на сегодня",
        "🔜 /tomorrow — расписание на завтра",
        "🗓 /week — расписание на учебную неделю",
        "📆 /date — расписание на выбранную дату",
        "",
        "📚 /hw — домашние задания группы",
        "➕ /hw_add — добавить задание (предмет → описание → срок)",
        "✅ /hw_done <id> — отметить задание выполненным",
        "🗑 /hw_del <id> — удалить задание",
        "⏰ /deadlines — ближайшие сроки сдачи",
        "",
        "⚙️ /settings — группа и утренние напоминания",
        "❓ /help — эта справка",
        "❌ /cancel — прервать начатый диалог",
    ]
    if is_admin:
        lines += ["", "👑 /admin — панель администратора: группы, расписание, роли"]
    return "\n".join(lines)


def help_text(is_admin: bool) -> str:
    """Текст /help: описание бота и список команд; администратору — с /admin."""
    return (
        "❓ Я бот расписания и домашних заданий Троицкого филиала ЧелГУ.\n"
        "Покажу расписание вашей группы, помогу вести домашние задания "
        "и напомню утром о занятиях.\n\n"
        f"Команды:\n{commands_text(is_admin)}\n\n"
        "Те же действия есть на клавиатуре меню. Если бот ждёт от вас ответа "
        "(например, предмет или дату), любая другая команда прервёт диалог."
    )


# -- /help и /cancel: работают в любом состоянии -------------------------------------


@system_router.message(Command("help"))
async def cmd_help(message: Message, user: User | None) -> None:
    """Показывает справку — на любом шаге диалога, поэтому без StateFilter.

    Администратору в списке команд добавляется /admin; сам диалог /help не прерывает.
    """
    await answer_long(message, help_text(user is not None and user.is_admin))


@system_router.message(Command("cancel"))
@system_router.callback_query(F.data == Cb.CANCEL)
async def cmd_cancel(event: Event, state: FSMContext) -> None:
    """Прерывает FSM-диалог («/cancel» или кнопка «❌ Отмена»); без диалога — «отменять нечего».

    Без StateFilter, как /help: команда должна работать на любом шаге диалога.
    """
    was_active = await state.get_state() is not None
    await state.clear()
    text = "❌ Диалог отменён. Выберите действие в меню ⬇️" if was_active else "Активного диалога нет — отменять нечего."
    if isinstance(event, CallbackQuery):
        await event.answer()
        await respond(event, text)
    else:
        await event.answer(text)


# -- /start и выбор группы -----------------------------------------------------------


def start_text(user: User) -> str:
    """Приветствие после /start: краткое описание бота и подсказка про меню и /help."""
    return (
        f"Привет, {user.first_name}! 👋\n"
        "Я бот расписания и домашних заданий Троицкого филиала ЧелГУ.\n\n"
        "📅 Расписание на сегодня, завтра, неделю и любую дату\n"
        "📚 Домашние задания и сроки сдачи вашей группы\n"
        "☀️ Утреннее напоминание с расписанием на день\n\n"
        "Действия — на клавиатуре внизу, список команд — /help."
    )


@router.message(Command("start"), StateFilter(None))
async def cmd_start(message: Message, state: FSMContext, svc: Services) -> None:
    """Регистрирует или обновляет пользователя, показывает меню; без группы — сразу список групп.

    StateFilter(None): команда выполняется только вне диалога.
    """
    await state.clear()
    telegram_user = message.from_user
    if telegram_user is None:  # в личном чате не бывает
        return
    me = await svc.users.register(telegram_user.id, telegram_user.username, telegram_user.full_name)
    await svc.reminders.sync_user(me.telegram_id)  # новый пользователь сразу попадает в планировщик
    await message.answer(start_text(me), reply_markup=main_menu(me.is_admin))
    if me.group_id is None:
        await show_group_choice(message, svc)


@router.callback_query(F.data.startswith(Cb.GROUP_PICK))
async def on_group_pick(
    callback: CallbackQuery, state: FSMContext, user: User | None, svc: Services
) -> None:
    """Студент выбрал группу (после /start или в /settings).

    Кнопка могла остаться от старого списка: если группу уже удалили, сообщаем об этом
    понятным текстом («грабли» п. 15), а не падаём.
    """
    await state.clear()
    if user is None:
        return await notify(callback, NOT_REGISTERED)
    group = await svc.schedule.groups.get_by_id(payload(callback.data))
    if group is None:
        return await notify(callback, "Эта группа уже удалена. Нажмите /start и выберите другую.")
    me = await svc.users.set_group(user.telegram_id, group.id)
    await callback.answer(f"Ваша группа: {group.name}")
    await respond(callback, f"✅ Ваша группа: {group.name}")
    # reply-меню нельзя поставить правкой — отправляем отдельным сообщением
    await callback.bot.send_message(
        chat_id(callback), "Выберите действие на клавиатуре меню ⬇️", reply_markup=main_menu(me.is_admin)
    )


# -- fallback: регистрируется последним ----------------------------------------------


@router.message()
async def fallback(message: Message, user: User | None) -> None:
    """Любой неопознанный ввод вне команд и шагов диалога — подсказка со списком команд.

    Роутер подключён последним: сюда доходит только то, что не перехватили команды, шаги диалогов
    и другие хендлеры сообщений; для кнопок ту же последнюю черту держит stale_callback ниже.
    """
    is_admin = user is not None and user.is_admin
    await answer_long(
        message,
        "🤔 Не понимаю это сообщение. Вот что я умею:\n\n"
        f"{commands_text(is_admin)}\n\n"
        "Или нажмите кнопку меню 👇",
    )


@router.callback_query()
async def stale_callback(callback: CallbackQuery) -> None:
    """Кнопка от старого меню или от чужого шага диалога — не оставляем её «висеть».

    Сюда попадает callback, не подошедший ни одному хендлеру выше: отвечаем всплывающим окном
    «Кнопка устарела», а не трейсбеком («грабли» п. 15).
    """
    await callback.answer("Кнопка устарела — отправьте команду ещё раз.")
