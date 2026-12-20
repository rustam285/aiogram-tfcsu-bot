"""Панель администратора (/admin): группы, расписание (пары), роли.

Весь роутер закрыт middleware admin_only — его хендлеры выполняются только для роли admin.
Диалог пары общий для добавления и редактирования: шаги те же (states.LessonForm),
а режим хранится в данных FSM (mode = «add» или «edit»).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from db.models import Lesson
from handlers.utils import (
    NO_RIGHTS,
    NOT_REGISTERED,
    Event,
    notify,
    respond,
    start_dialog,
)
from keyboards import inline as kb
from keyboards.callbacks import Cb, payload
from keyboards.reply import Btn
from services import Services
from services.exceptions import ValidationError
from services.schedule import PAIR_TIMES, WEEKDAY_ALIASES, WEEKDAY_NAMES, week_label
from states import GroupForm, LessonForm, RoleForm

router = Router(name="admin")


@router.callback_query.middleware
@router.message.middleware
async def admin_only(handler: Callable, event: Event, data: dict) -> Any:
    """Пропускает к хендлерам роутера только администраторов.

    Если роль сняли посреди диалога, диалог сбрасывается — пользователь не застревает в шаге,
    на который больше нет прав. Остальным middleware отвечает сама: NOT_REGISTERED, если
    пользователь ещё не нажимал /start, иначе NO_RIGHTS.
    """
    user = data.get("user")
    if user is not None and user.is_admin:
        return await handler(event, data)
    state: FSMContext | None = data.get("state")
    if state is not None and await state.get_state() is not None:
        await state.clear()
    # Middleware, а не фильтр: ответ уже отдан здесь, хендлер не вызывается — обновление
    # считается обработанным и до fallback не дойдёт (второго ответа не будет, «грабли» п. 2).
    return await notify(event, NOT_REGISTERED if user is None else NO_RIGHTS)


ADMIN_MENU_TEXT = (
    "👑 Панель администратора\n\n"
    "👥 Группы — добавить, переименовать, удалить\n"
    "📅 Расписание — пары любой группы\n"
    "🔑 Роли — выдать или снять роль администратора"
)
GROUPS_TEXT = "👥 Группы.\nНазвание — пары группы, ✏️ — переименовать, 🗑 — удалить."
LESSONS_TEXT = "📅 Расписание. Выберите группу:"
ROLES_TEXT = (
    "🔑 Роли администратора.\n\n"
    "Роль выдают и снимают по Telegram ID пользователя.\n"
    "Свой ID пользователь видит в /settings."
)


# -- главное меню ---------------------------------------------------------------------


@router.message(Command("admin"), StateFilter(None))
@router.message(F.text == Btn.ADMIN, StateFilter(None))
async def cmd_admin(message: Message) -> None:
    """Показывает главное меню администратора (/admin или кнопка «👑 Панель администратора»).

    Обе регистрации с StateFilter(None): без фильтра команда сработала бы в любом состоянии
    и перехватила ответ пользователя на шаге диалога («грабли» п. 1).
    """
    await message.answer(ADMIN_MENU_TEXT, reply_markup=kb.admin_menu_kb())


@router.callback_query(F.data == Cb.ADMIN_MENU)
async def admin_menu(callback: CallbackQuery, state: FSMContext) -> None:
    """Открывает главное меню по кнопке «👑 Панель администратора»: активный диалог сбрасывается."""
    await state.clear()
    await callback.answer()
    await respond(callback, ADMIN_MENU_TEXT, kb.admin_menu_kb())


# -- группы ---------------------------------------------------------------------------


async def show_groups(event: Event, svc: Services, note: str = "") -> None:
    """Экран групп с кнопками «✏️» и «🗑»; note — итог последнего действия перед текстом экрана."""
    groups = await svc.admin.groups.get_all()
    await respond(event, note + GROUPS_TEXT, kb.groups_admin_kb(groups))


@router.callback_query(F.data == Cb.ADMIN_GROUPS)
async def admin_groups(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Открывает экран групп: навигационная кнопка, активный диалог сбрасывается."""
    await state.clear()
    await callback.answer()
    await show_groups(callback, svc)


@router.callback_query(F.data == Cb.GROUP_ADD)
async def group_add(callback: CallbackQuery, state: FSMContext) -> None:
    """Начало диалога добавления группы: ставит GroupForm.name и просит название."""
    await start_dialog(state, GroupForm.name)
    await callback.answer()
    await respond(callback, "Введите название новой группы (например, ТСПД-203):", kb.cancel_kb())


@router.message(GroupForm.name)
async def group_name_input(message: Message, state: FSMContext, svc: Services) -> None:
    """Шаг GroupForm.name: создаёт группу и показывает список с отметкой об успехе.

    Название проверяет сервис: при ошибке (ValidationError) состояние не сбрасывается —
    on_bot_error покажет «⚠️ …», и пользователь отвечает на тот же шаг снова.
    """
    group = await svc.admin.create_group(message.text)
    await state.clear()
    await show_groups(message, svc, note=f"✅ Группа «{group.name}» создана.\n\n")


@router.callback_query(F.data.startswith(Cb.GROUP_RENAME))
async def group_rename(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Начало переименования: ставит GroupForm.new_name, id группы — в данных FSM."""
    group = await svc.admin.get_group(payload(callback.data))
    await start_dialog(state, GroupForm.new_name, group_id=group.id)
    await callback.answer()
    await respond(callback, f"Введите новое название группы «{group.name}»:", kb.cancel_kb())


@router.message(GroupForm.new_name)
async def group_new_name_input(message: Message, state: FSMContext, svc: Services) -> None:
    """Шаг GroupForm.new_name: переименовывает группу по form["group_id"] и показывает список."""
    form = await state.get_data()
    group = await svc.admin.rename_group(form["group_id"], message.text)
    await state.clear()
    await show_groups(message, svc, note=f"✅ Группа переименована в «{group.name}».\n\n")


@router.callback_query(F.data.startswith(Cb.GROUP_ASK_DELETE))
async def group_ask_delete(callback: CallbackQuery, svc: Services) -> None:
    """Удаление группы — только после inline-подтверждения."""
    group = await svc.admin.get_group(payload(callback.data))
    lessons, homework = await svc.admin.group_counts(group.id)
    await callback.answer()
    await respond(
        callback,
        f"🗑 Удалить группу «{group.name}»?\n\n"
        f"Вместе с ней удалятся её пары ({lessons}) и домашние задания ({homework}), "
        "а студенты группы смогут выбрать другую.",
        kb.confirm_kb("Да, удалить", f"{Cb.GROUP_DELETE}{group.id}", Cb.ADMIN_GROUPS),
    )


@router.callback_query(F.data.startswith(Cb.GROUP_DELETE))
async def group_delete(callback: CallbackQuery, svc: Services) -> None:
    """Удаляет группу после подтверждения (grp:rm:<id>) и показывает обновлённый список."""
    group = await svc.admin.delete_group(payload(callback.data))
    await callback.answer(f"Группа «{group.name}» удалена")
    await show_groups(callback, svc, note=f"🗑 Группа «{group.name}» удалена.\n\n")


# -- расписание: список пар группы -----------------------------------------------------


@router.callback_query(F.data == Cb.ADMIN_LESSONS)
async def admin_lessons(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Открывает выбор группы для просмотра пар; активный диалог сбрасывается."""
    await state.clear()
    await callback.answer()
    await respond(callback, LESSONS_TEXT, kb.choose_group_kb(await svc.admin.groups.get_all()))


async def show_lessons(event: Event, svc: Services, group_id: int, note: str = "") -> None:
    """Список пар группы с кнопками-карточками; note — итог последнего действия."""
    group = await svc.admin.get_group(group_id)
    lessons = await svc.admin.lessons.list_for_group(group_id)
    text = (
        f"{note}📅 Пары группы «{group.name}» — {len(lessons)} шт.\n"
        "Нажмите на пару, чтобы изменить или удалить её."
    )
    await respond(event, text, kb.lessons_kb(group_id, lessons))


@router.callback_query(F.data.startswith(Cb.LESSONS_OF_GROUP))
async def group_lessons(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Показывает пары выбранной группы (lsn:group:<id>); активный диалог сбрасывается."""
    await state.clear()
    await callback.answer()
    await show_lessons(callback, svc, payload(callback.data))


# -- шаги диалога пары: общие для добавления и редактирования --------------------------

_INVALID = object()  # признак неверного ввода (None — допустимое значение: «обе недели», «пропустить»)

# Ключи текстовых синонимов должны быть в нижнем регистре: _typed приводит ввод к нижнему регистру.
WEEKDAY_CHOICES: dict[str, int] = {**WEEKDAY_ALIASES, **{str(day): day for day in WEEKDAY_NAMES}}
# «нечетная»/«четная» дублируют варианты с «ё»: _typed не заменяет «ё» на «е».
WEEK_CHOICES: dict[str, int | None] = {
    "1": 1, "1-я": 1, "первая": 1, "нечётная": 1, "нечетная": 1,
    "2": 2, "2-я": 2, "вторая": 2, "чётная": 2, "четная": 2,
    "0": None, "обе": None, "обе недели": None, "каждая": None, "каждую": None, "всегда": None,
}
PAIR_CHOICES: dict[str, int] = {str(number): number for number in PAIR_TIMES}
TYPE_CHOICES: dict[str, str | None] = {
    "лек": "лекция", "лекция": "лекция", "л": "лекция",
    "пз": "пз", "практика": "пз",
    "лб": "лб", "лаб": "лб", "лабораторная": "лб",
    "-": None, "пропустить": None, "нет": None, "skip": None,
}
SKIP_WORDS = frozenset({"-", "пропустить", "нет", "skip", "без"})


def _typed(event: Event) -> str:
    """Текст ответа для сравнения с ключами словарей-выборов: без пробелов и в нижнем регистре."""
    return (event.text or "").strip().lower()


def _choice(
    aliases: dict[str, Any], from_callback: Callable[[str], Any]
) -> Callable[[Event], Any]:
    """Разбор шага-выбора: значение из кнопки или текстовый синоним."""

    def parse(event: Event) -> Any:
        """Кнопка — значение из callback_data; текст — синоним из aliases, иначе _INVALID."""
        if isinstance(event, CallbackQuery):
            return from_callback(event.data)
        return aliases.get(_typed(event), _INVALID)

    return parse


def _callback_week(data: str) -> int | None:
    """Неделя из callback_data: «lsn:wk:0» → None (обе недели), иначе 1 или 2."""
    return payload(data) or None  # 0 = обе недели


def _callback_type(data: str) -> str | None:
    """Тип занятия из callback_data: «lsn:tp:-» → None (занятие без типа).

    None в callback_data не положить, поэтому отсутствие типа кодируется строкой «-».
    """
    value = data.removeprefix(Cb.LESSON_TYPE)
    return None if value == "-" else value


def _parse_subject(event: Event) -> Any:
    """Название предмета: любой непустой текст; кнопкой этот шаг не завершить — _INVALID."""
    if isinstance(event, Message) and event.text and event.text.strip():
        return event.text
    return _INVALID


def _parse_optional_text(event: Event) -> Any:
    """Необязательное поле: «Пропустить», пустой текст или слово из SKIP_WORDS дают None."""
    if isinstance(event, CallbackQuery):
        return None
    text = (event.text or "").strip()
    if not text or text.lower() in SKIP_WORDS:
        return None
    return text


def _week_of(lesson: Lesson) -> str:
    """Подпись недели для карточки: «1-я неделя (нечётная)» или «обе недели»."""
    return week_label(lesson.week_number) if lesson.week_number is not None else "обе недели"


@dataclass(frozen=True)
class FieldSpec:
    """Одно поле пары: как его спросить, разобрать и показать."""

    field: str  # имя колонки в БД
    state: State
    name: str  # «день недели» — для приглашения при редактировании
    add_title: str  # «Выберите день недели:» — для шага добавления
    hint: str  # что ответить при неверном вводе
    keyboard: Callable[[], InlineKeyboardMarkup]
    parse: Callable[[Event], Any]
    show: Callable[[Lesson], str]  # текущее значение

    def add_prompt(self, group_name: str, number: int) -> str:
        """Приглашение шага добавления: «Новая пара — группа …, шаг N из 7»."""
        return (
            f"📅 Новая пара — группа {group_name}\n\n"
            f"Шаг {number} из {len(ADD_ORDER)}. {self.add_title}"
        )

    def edit_prompt(self, lesson: Lesson) -> str:
        """Приглашение при редактировании поля: показывает текущее значение через FieldSpec.show."""
        return f"✏️ Пара #{lesson.id}. Укажите {self.name} (сейчас: {self.show(lesson)})."


WEEKDAY = FieldSpec(
    "weekday", LessonForm.weekday, "день недели", "Выберите день недели:",
    "Выберите день недели кнопкой или напишите «пн»…«вс».",
    kb.weekday_kb, _choice(WEEKDAY_CHOICES, payload), lambda lesson: WEEKDAY_NAMES[lesson.weekday],
)
WEEK = FieldSpec(
    "week_number", LessonForm.week, "неделю", "Выберите неделю:",
    "Выберите неделю кнопкой или напишите 1, 2 или «обе».",
    kb.week_kb, _choice(WEEK_CHOICES, _callback_week), _week_of,
)
PAIR = FieldSpec(
    "pair_number", LessonForm.pair_number, "номер пары", "Выберите номер пары:",
    "Выберите номер пары (1–8) кнопкой или напишите цифру.",
    kb.pair_kb, _choice(PAIR_CHOICES, payload),
    lambda lesson: f"{lesson.pair_number} ({PAIR_TIMES[lesson.pair_number]})",
)
SUBJECT = FieldSpec(
    "subject", LessonForm.subject, "предмет", "Предмет — отправьте название текстом:",
    "Отправьте название предмета обычным сообщением.",
    kb.cancel_kb, _parse_subject, lambda lesson: lesson.subject,
)
TYPE = FieldSpec(
    "lesson_type", LessonForm.lesson_type, "тип занятия", "Тип занятия:",
    "Выберите тип кнопкой или напишите «лекция», «пз», «лб» либо «пропустить».",
    kb.lesson_type_kb, _choice(TYPE_CHOICES, _callback_type),
    lambda lesson: lesson.lesson_type or "не задан",
)
ROOM = FieldSpec(
    "room", LessonForm.room, "аудиторию", "Аудитория — отправьте текстом или нажмите «Пропустить»:",
    "Отправьте аудиторию текстом или нажмите «Пропустить».",
    kb.skip_kb, _parse_optional_text, lambda lesson: lesson.room or "не задана",
)
TEACHER = FieldSpec(
    "teacher", LessonForm.teacher, "преподавателя",
    "Преподаватель — отправьте текстом или нажмите «Пропустить»:",
    "Отправьте ФИО преподавателя текстом или нажмите «Пропустить».",
    kb.skip_kb, _parse_optional_text, lambda lesson: lesson.teacher or "не задан",
)

# Порядок таблицы задаёт последовательность шагов добавления («шаг N из 7») и набор полей пары.
ADD_ORDER: tuple[FieldSpec, ...] = (WEEKDAY, WEEK, PAIR, SUBJECT, TYPE, ROOM, TEACHER)
FIELD_SPECS = {spec.field: spec for spec in ADD_ORDER}  # имя колонки → спецификация (для lsn:fld)


def lesson_card_text(group_name: str, lesson: Lesson) -> str:
    """Карточка пары: поля в порядке ADD_ORDER, вместо пустых — «не задан» / «не задана»."""
    return "\n".join(
        [
            f"📅 Пара #{lesson.id} — группа {group_name}",
            "",
            f"День: {WEEKDAY.show(lesson)}, {WEEK.show(lesson)}",
            f"Пара: {PAIR.show(lesson)}",
            f"Предмет: {SUBJECT.show(lesson)}",
            f"Тип занятия: {TYPE.show(lesson)}",
            f"Аудитория: {ROOM.show(lesson)}",
            f"Преподаватель: {TEACHER.show(lesson)}",
        ]
    )


async def show_lesson(event: Event, svc: Services, lesson: Lesson, headline: str = "") -> None:
    """Карточка пары с кнопками полей и удалением; headline — итог последнего действия."""
    group = await svc.admin.get_group(lesson.group_id)
    await respond(event, headline + lesson_card_text(group.name, lesson), kb.lesson_card_kb(lesson))


async def _step(event: Event, state: FSMContext, svc: Services, spec: FieldSpec) -> None:
    """Обрабатывает ввод одного поля: в режиме edit сохраняет его, в режиме add ведёт дальше."""
    value = spec.parse(event)
    if value is _INVALID:
        return await notify(event, spec.hint)
    if isinstance(event, CallbackQuery):
        await event.answer()  # снимаем «часики» у кнопки — шаг принят
    form = await state.get_data()
    if form.get("mode") == "edit":
        lesson = await svc.admin.update_lesson(form["lesson_id"], **{spec.field: value})
        await state.clear()
        return await show_lesson(event, svc, lesson, headline="✅ Изменения сохранены.\n\n")

    form[spec.field] = value
    await state.update_data({spec.field: value})  # поля копятся в FSM до сохранения последним шагом
    position = ADD_ORDER.index(spec)
    if position + 1 < len(ADD_ORDER):
        following = ADD_ORDER[position + 1]
        await state.set_state(following.state)
        await respond(
            event, following.add_prompt(form["group_name"], position + 2), following.keyboard()
        )
        return
    lesson = await svc.admin.add_lesson(
        form["group_id"],
        weekday=form["weekday"],
        week_number=form["week_number"],
        pair_number=form["pair_number"],
        subject=form["subject"],
        lesson_type=form["lesson_type"],
        room=form["room"],
        teacher=form["teacher"],
    )
    await state.clear()
    await show_lesson(event, svc, lesson, headline="✅ Пара добавлена в расписание.\n\n")


@router.callback_query(LessonForm.weekday, F.data.startswith(Cb.LESSON_WEEKDAY))
@router.message(LessonForm.weekday)
async def lesson_weekday_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «день недели» (LessonForm.weekday): кнопки lsn:wd:1–7 или текст «пн»…«вс».

    Шаги диалога фильтруются по состоянию («грабли» п. 1); префикс lsn:wd: не даёт шагу
    съесть чужие кнопки — админ-роутер стоит раньше роутеров студентов и fallback.
    """
    await _step(event, state, svc, WEEKDAY)


@router.callback_query(LessonForm.week, F.data.startswith(Cb.LESSON_WEEK))
@router.message(LessonForm.week)
async def lesson_week_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «неделя» (LessonForm.week): кнопки lsn:wk:1/2/0 или текст «1», «обе», «нечётная»…"""
    await _step(event, state, svc, WEEK)


@router.callback_query(LessonForm.pair_number, F.data.startswith(Cb.LESSON_PAIR))
@router.message(LessonForm.pair_number)
async def lesson_pair_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «номер пары» (LessonForm.pair_number): кнопки lsn:pr:1–8 или текст с цифрой."""
    await _step(event, state, svc, PAIR)


@router.message(LessonForm.subject)
async def lesson_subject_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «предмет» (LessonForm.subject): только текст — кнопкой шаг не завершить."""
    await _step(event, state, svc, SUBJECT)


@router.callback_query(LessonForm.lesson_type, F.data.startswith(Cb.LESSON_TYPE))
@router.message(LessonForm.lesson_type)
async def lesson_type_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «тип занятия» (LessonForm.lesson_type): кнопки lsn:tp: или текст «лекция», «пз», «лб»…"""
    await _step(event, state, svc, TYPE)


@router.callback_query(LessonForm.room, F.data == Cb.LESSON_SKIP)
@router.message(LessonForm.room)
async def lesson_room_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «аудитория» (LessonForm.room): текст, кнопка «Пропустить» или слово-синоним SKIP_WORDS."""
    await _step(event, state, svc, ROOM)


@router.callback_query(LessonForm.teacher, F.data == Cb.LESSON_SKIP)
@router.message(LessonForm.teacher)
async def lesson_teacher_step(event: Event, state: FSMContext, svc: Services) -> None:
    """Шаг «преподаватель» (LessonForm.teacher): текст, кнопка «Пропустить» или слово-синоним."""
    await _step(event, state, svc, TEACHER)


# -- пара: карточка, добавление, редактирование, удаление ------------------------------


@router.callback_query(F.data.startswith(Cb.LESSON_ADD))
async def lesson_add(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Начало FSM-диалога: группа уже выбрана, дальше день недели → неделя → пара → …"""
    group = await svc.admin.get_group(payload(callback.data))
    await start_dialog(state, LessonForm.weekday, mode="add", group_id=group.id, group_name=group.name)
    await callback.answer()
    await respond(callback, WEEKDAY.add_prompt(group.name, 1), WEEKDAY.keyboard())


@router.callback_query(F.data.startswith(Cb.LESSON_OPEN))
async def lesson_open(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Открывает карточку пары (lsn:edit:<id>); активный диалог сбрасывается."""
    await state.clear()
    lesson = await svc.admin.get_lesson(payload(callback.data))
    await callback.answer()
    await show_lesson(callback, svc, lesson)


@router.callback_query(F.data.startswith(Cb.LESSON_FIELD))
async def lesson_edit_field(callback: CallbackQuery, state: FSMContext, svc: Services) -> None:
    """Редактирование одного поля: тот же шаг диалога, что и при добавлении.

    mode="edit": после сохранения поля диалог сразу завершается возвратом к карточке.
    """
    _, _, lesson_id, field = callback.data.split(":")  # формат lsn:fld:<id пары>:<имя поля>
    spec = FIELD_SPECS.get(field)
    if spec is None:
        # Имя поля приходит из callback: сверка с таблицей оставляет в update_lesson
        # только колонки из ADD_ORDER, остальное — ValidationError пользователю.
        raise ValidationError("У пары нет такого поля. Откройте пару ещё раз.")
    lesson = await svc.admin.get_lesson(int(lesson_id))
    await start_dialog(state, spec.state, mode="edit", lesson_id=lesson.id)
    await callback.answer()
    await respond(callback, spec.edit_prompt(lesson), spec.keyboard())


@router.callback_query(F.data.startswith(Cb.LESSON_ASK_DELETE))
async def lesson_ask_delete(callback: CallbackQuery, svc: Services) -> None:
    """Подтверждение удаления пары: карточка повторяется, «Отмена» возвращает к ней (lsn:del:<id>)."""
    lesson = await svc.admin.get_lesson(payload(callback.data))
    group = await svc.admin.get_group(lesson.group_id)
    await callback.answer()
    await respond(
        callback,
        f"❌ Удалить пару?\n\n{lesson_card_text(group.name, lesson)}",
        kb.confirm_kb("Да, удалить", f"{Cb.LESSON_DELETE}{lesson.id}", f"{Cb.LESSON_OPEN}{lesson.id}"),
    )


@router.callback_query(F.data.startswith(Cb.LESSON_DELETE))
async def lesson_delete(callback: CallbackQuery, svc: Services) -> None:
    """Удаляет пару после подтверждения (lsn:rm:<id>) и возвращает к списку пар группы."""
    lesson = await svc.admin.delete_lesson(payload(callback.data))
    await callback.answer("Пара удалена")
    await show_lessons(callback, svc, lesson.group_id, note=f"🗑 Пара «{lesson.subject}» удалена.\n\n")


# -- роли ------------------------------------------------------------------------------


def _telegram_id(text: str | None) -> int:
    """Telegram ID из ответа: положительное целое, иначе ValidationError с подсказкой.

    isascii() обязателен: isdigit() принимает и не-ASCII цифры («١٢٣»), а ID состоит
    только из цифр 0–9 (ASCII); за счёт этой же проверки не проходят «+», минус и пробелы внутри.
    """
    value = (text or "").strip()
    if not (value.isascii() and value.isdigit()) or int(value) <= 0:
        raise ValidationError("Telegram ID — это число. Например: 123456789.")
    return int(value)


@router.callback_query(F.data == Cb.ADMIN_ROLES)
async def admin_roles(callback: CallbackQuery, state: FSMContext) -> None:
    """Открывает экран ролей; активный диалог сбрасывается."""
    await state.clear()
    await callback.answer()
    await respond(callback, ROLES_TEXT, kb.roles_kb())


@router.callback_query(F.data == Cb.ROLE_GRANT)
async def role_grant(callback: CallbackQuery, state: FSMContext) -> None:
    """Начало выдачи роли: ставит RoleForm.grant_id и просит Telegram ID."""
    await start_dialog(state, RoleForm.grant_id)
    await callback.answer()
    await respond(
        callback, "Отправьте Telegram ID пользователя, которому выдать роль администратора:", kb.cancel_kb()
    )


@router.message(RoleForm.grant_id)
async def role_grant_input(message: Message, state: FSMContext, svc: Services) -> None:
    """Шаг RoleForm.grant_id: выдаёт роль администратора пользователю по введённому ID."""
    user = await svc.admin.grant_admin(_telegram_id(message.text))
    await state.clear()
    await message.answer(f"✅ {user.full_name} (id {user.telegram_id}) теперь администратор.")


@router.callback_query(F.data == Cb.ROLE_REVOKE)
async def role_revoke(callback: CallbackQuery, state: FSMContext) -> None:
    """Начало снятия роли: ставит RoleForm.revoke_id и просит Telegram ID."""
    await start_dialog(state, RoleForm.revoke_id)
    await callback.answer()
    await respond(
        callback, "Отправьте Telegram ID пользователя, у которого снять роль администратора:", kb.cancel_kb()
    )


@router.message(RoleForm.revoke_id)
async def role_revoke_input(message: Message, state: FSMContext, svc: Services) -> None:
    """Шаг RoleForm.revoke_id: снимает роль администратора по введённому ID.

    Роль главного администратора (ADMIN_ID из .env) снять нельзя — сервис отклонит с подсказкой.
    """
    user = await svc.admin.revoke_admin(_telegram_id(message.text))
    await state.clear()
    await message.answer(f"✅ С пользователя {user.full_name} (id {user.telegram_id}) снята роль администратора.")
