"""Сценарии приёмки раздела 10 ТЗ — на «fake Telegram»: настоящий Dispatcher, без сети и токена.

Номера сценариев в комментариях соответствуют пунктам раздела 10 ТЗ.
Сценарий 1 (запуск start.bat) и 9 (напоминание по часам) проверяются вручную;
здесь покрыта логика, которая от токена не зависит.
"""

from datetime import date

from aiogram.methods import SendMessage
from aiogram.types import ReplyKeyboardMarkup

from bot_helpers import (
    ADMIN,
    IVAN,
    MARIA,
    actor,
    assert_replied,
    bot_texts,
    buttons,
    get_dispatcher,
    last_text,
    pick_date,
    register,
    run_scenario,
    text_with,
)
from handlers import common
from keyboards.reply import Btn


# -- сценарий 2: новый пользователь ----------------------------------------------------


def test_start_registers_user_and_offers_group_choice(services) -> None:
    async def scenario(env) -> None:
        ivan = actor(env, IVAN)
        await ivan.send("/start")
        assert_replied(ivan, "Привет, Иван", "Выберите свою группу")
        assert {"grp:pick:1", "grp:pick:2"} <= buttons(ivan)

        user = await services.users.get(IVAN)
        assert user is not None and user.group_id is None
        assert user.reminders_enabled and user.reminder_time == "07:00"

        await ivan.click("grp:pick:1")
        assert_replied(ivan, "✅ Ваша группа: ТСПД-201")
        assert (await services.users.get(IVAN)).group_id == 1

    run_scenario(services, scenario)


def test_after_group_choice_commands_work_without_asking_again(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        for command in ("/today", "/hw", "/week", "/deadlines"):
            await ivan.send(command)
            assert "Выберите свою группу" not in last_text(ivan)

    run_scenario(services, scenario)


def test_root_admin_gets_admin_role_at_start(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, None)
        assert (await services.users.get(ADMIN)).is_admin
        assert_replied(admin, "Привет, Админ")
        # вместе с приветствием приходит главное меню с кнопкой админ-панели
        sent = env.calls.all(SendMessage)[0]
        assert sent.text.startswith("Привет, Админ")
        assert isinstance(sent.reply_markup, ReplyKeyboardMarkup)
        texts = [button.text for row in sent.reply_markup.keyboard for button in row]
        assert Btn.ADMIN in texts and Btn.TODAY in texts

    run_scenario(services, scenario)


def test_student_menu_has_no_admin_button(services) -> None:
    async def scenario(env) -> None:
        await register(env, IVAN, None)
        sent = env.calls.all(SendMessage)[0]
        texts = [button.text for row in sent.reply_markup.keyboard for button in row]
        assert Btn.ADMIN not in texts and len(texts) == 8

    run_scenario(services, scenario)


def test_commands_before_start_ask_to_register_once(services) -> None:
    async def scenario(env) -> None:
        ivan = actor(env, IVAN)
        await ivan.send("/today")
        replies = bot_texts(ivan)
        assert len(replies) == 1 and "/start" in replies[0]  # без второго ответа от fallback

    run_scenario(services, scenario)


# -- сценарий 3: расписание на сегодня --------------------------------------------------


def test_today_shows_pairs_and_reports_empty_day(services) -> None:
    async def scenario(env) -> None:
        maria = await register(env, MARIA, 2)
        await maria.send("/today")  # суббота 19.12 — пар нет
        assert last_text(maria).endswith("Группа: ТСПД-202\n\nЗанятий нет")

        services.today = lambda: date(2026, 12, 17)  # четверг 2-й (чётной) недели
        await maria.send("/today")
        text = last_text(maria)
        assert "📅 Расписание на сегодня, 17.12 (четверг) · 2-я неделя (чётная)" in text
        assert "3. 11:20–12:50 — Программирование (лекция), ауд. 302, преп. Петров А. С." in text

    run_scenario(services, scenario)


def test_tomorrow(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/tomorrow")  # воскресенье 20.12
        assert "📅 Расписание на завтра, 20.12 (воскресенье)" in last_text(ivan)

    run_scenario(services, scenario)


def test_week_shows_the_whole_week_in_one_message(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/week")
        text = last_text(ivan)
        assert "🗓 Расписание группы ТСПД-201" in text
        assert "Неделя 14.12–19.12 · 2-я неделя (чётная)" in text
        for weekday in ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"):
            assert f"📆 {weekday}" in text
        assert "1. 08:00–09:30 — Математическая логика и теория алгоритмов (лекция), ауд. 209" in text
        schedules = [item for item in bot_texts(ivan) if "🗓 Расписание группы" in item]
        assert len(schedules) == 1 and len(text) < 4000  # неделя укладывается в одно сообщение

    run_scenario(services, scenario)


# -- сценарии 4 и 5: разные группы, чётность недели, выбор даты -------------------------


def test_date_picker_returns_schedule_for_chosen_day(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/date")
        assert last_text(ivan) == "Выберите год:"
        await ivan.click("year_2026")
        assert "Выберите месяц (2026)" in last_text(ivan)
        await ivan.click("month_2026_12")
        assert "Выберите день: Декабрь 2026" in last_text(ivan)
        assert "day_2026_12_31" in buttons(ivan) and "day_2026_12_32" not in buttons(ivan)
        await ivan.click("day_2026_12_21")
        assert "📅 Расписание на 21.12 (понедельник)" in last_text(ivan)

    run_scenario(services, scenario)


def test_groups_see_different_schedules_and_weeks_alternate(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        maria = await register(env, MARIA, 2)
        monday_week_1 = await pick_date(ivan, 2026, 12, 21)
        monday_week_2 = await pick_date(ivan, 2026, 12, 28)
        assert "Группа: ТСПД-201" in monday_week_1
        assert "Интернет-технологии (лекция), ауд. 215" in monday_week_1
        assert "Математическая логика" not in monday_week_1
        assert "Математическая логика и теория алгоритмов (лекция), ауд. 209" in monday_week_2
        assert "Интернет-технологии" not in monday_week_2

        wednesday_week_2 = await pick_date(maria, 2026, 12, 16)
        wednesday_week_1 = await pick_date(maria, 2026, 12, 23)
        assert "Группа: ТСПД-202" in wednesday_week_2
        assert "📅 Расписание на 16.12 (среда) · 2-я неделя (чётная)" in wednesday_week_2
        assert "1. 08:00–09:30 — Физика (лекция), ауд. 12" in wednesday_week_2
        assert "Группа: ТСПД-202" not in monday_week_1  # другая группа — другое расписание
        assert wednesday_week_1.endswith("Группа: ТСПД-202\n\nЗанятий нет")  # у ТСПД-202 среда есть только на 2-й неделе
        # пара «на обеих неделях» видна и в чётную, и в нечётную неделю
        for friday in (18, 25):
            assert "4. 13:15–14:45 — История (лекция), ауд. 215" in await pick_date(maria, 2026, 12, friday)

    run_scenario(services, scenario)


def test_date_picker_offers_group_choice_when_group_is_missing(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, None)
        before = len(bot_texts(ivan))
        await ivan.send("/date")
        replies = bot_texts(ivan)[before:]
        assert len(replies) == 1 and "Выберите свою группу" in replies[0]  # fallback молчит
        assert "grp:pick:1" in buttons(ivan)
        await ivan.click("grp:pick:2")
        await ivan.send("/date")
        assert "Выберите год:" in last_text(ivan)

    run_scenario(services, scenario)


# -- сценарий 6: администратор ведёт расписание -----------------------------------------


def test_admin_adds_edits_and_deletes_pair(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, 2)
        await admin.send("/admin")
        await admin.click("adm:lessons")
        await admin.click("lsn:group:2")
        await admin.click("lsn:add:2")
        await admin.click("lsn:wd:6")  # суббота
        await admin.click("lsn:wk:1")  # 1-я неделя
        await admin.click("lsn:pr:2")
        await admin.send("Кибербезопасность")
        await admin.click("lsn:tp:пз")
        await admin.send("12")
        await admin.send("Сидоров В. В.")
        assert_replied(admin, "✅ Пара добавлена", "Предмет: Кибербезопасность", "Аудитория: 12")

        lesson = next(
            item for item in await services.admin.lessons.list_for_group(2)
            if item.subject == "Кибербезопасность"
        )
        assert (lesson.weekday, lesson.week_number, lesson.pair_number) == (6, 1, 2)
        assert (lesson.lesson_type, lesson.room, lesson.teacher) == ("пз", "12", "Сидоров В. В.")

        # пара видна только на 1-й (нечётной) неделе
        maria = await register(env, MARIA, 2)
        assert "Кибербезопасность" not in await pick_date(maria, 2026, 12, 19)  # 2-я неделя
        assert (
            "2. 09:40–11:10 — Кибербезопасность (пз), ауд. 12, преп. Сидоров В. В."
            in await pick_date(maria, 2026, 12, 26)  # 1-я неделя
        )

        # редактирование полей с карточки
        await admin.click(f"lsn:fld:{lesson.id}:room")
        await admin.send("301")
        await admin.click(f"lsn:fld:{lesson.id}:week_number")
        await admin.click("lsn:wk:0")  # обе недели
        edited = await services.admin.get_lesson(lesson.id)
        assert edited.room == "301" and edited.week_number is None
        assert "Кибербезопасность (пз), ауд. 301" in await pick_date(maria, 2026, 12, 19)

        # удаление с подтверждением
        await admin.click(f"lsn:del:{lesson.id}")
        assert "Удалить пару?" in last_text(admin)
        assert await services.admin.lessons.get(lesson.id) is not None  # пока не подтверждено
        await admin.click(f"lsn:rm:{lesson.id}")
        assert await services.admin.lessons.get(lesson.id) is None
        assert "Пара «Кибербезопасность» удалена" in text_with(admin, "удалена")

    run_scenario(services, scenario)


def test_lesson_dialog_accepts_typed_answers_and_rejects_garbage(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, None)
        await admin.send("/admin")
        await admin.click("adm:lessons")
        await admin.click("lsn:group:1")
        await admin.click("lsn:add:1")
        await admin.send("вс")  # день недели текстом
        await admin.send("обе")
        await admin.send("8")
        await admin.send("Биология")
        await admin.send("лб")
        await admin.send("пропустить")
        await admin.send("-")
        lesson = next(item for item in await services.admin.lessons.list_for_group(1) if item.subject == "Биология")
        assert (lesson.weekday, lesson.week_number, lesson.pair_number) == (7, None, 8)

        await admin.send("/admin")
        await admin.click("adm:lessons")
        await admin.click("lsn:group:1")
        await admin.click("lsn:add:1")
        await admin.send("когда-нибудь")  # не день недели — бот подсказывает и ждёт
        assert "Выберите день недели кнопкой" in last_text(admin)
        assert await admin.state().get_state() is not None  # диалог не прерван
        await admin.click("cancel")
        assert await admin.state().get_state() is None
        assert "Диалог отменён" in text_with(admin, "Диалог отменён")

    run_scenario(services, scenario)


def test_admin_groups_create_rename_delete(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, None)
        await admin.send("/admin")
        await admin.click("adm:groups")
        await admin.click("grp:add")
        await admin.send("ТСПД-203")
        assert_replied(admin, "Группа «ТСПД-203» создана")
        group = next(g for g in await services.admin.groups.get_all() if g.name == "ТСПД-203")

        await admin.click("grp:add")
        await admin.send("тспд-203")
        assert "уже существует" in last_text(admin)
        await admin.send("/cancel")
        assert "Диалог отменён" in last_text(admin)

        await admin.send("/admin")  # после отмены возвращаемся в панель
        await admin.click("adm:groups")
        await admin.click(f"grp:rn:{group.id}")
        await admin.send("ТСПД-204")
        assert "переименована в «ТСПД-204»" in text_with(admin, "переименована")
        group = next(g for g in await services.admin.groups.get_all() if g.name == "ТСПД-204")

        await admin.click(f"grp:del:{group.id}")
        assert "Удалить группу «ТСПД-204»?" in last_text(admin)
        assert await services.admin.groups.get_by_id(group.id) is not None  # ждём подтверждения
        await admin.click(f"grp:rm:{group.id}")
        assert await services.admin.groups.get_by_id(group.id) is None
        assert "Группа «ТСПД-204» удалена" in text_with(admin, "удалена")

    run_scenario(services, scenario)


def test_deleting_a_group_resets_its_students(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, None)
        ivan = await register(env, IVAN, 2)
        group = await services.admin.groups.get_by_id(2)
        await admin.send("/admin")
        await admin.click("adm:groups")
        await admin.click(f"grp:del:{group.id}")
        assert "её пары (8) и домашние задания (1)" in last_text(admin)
        await admin.click(f"grp:rm:{group.id}")

        assert (await services.users.get(IVAN)).group_id is None
        before = len(bot_texts(ivan))
        await ivan.send("/today")
        replies = bot_texts(ivan)[before:]
        assert len(replies) == 1 and "Выберите свою группу" in replies[0]

    run_scenario(services, scenario)


def test_student_cannot_use_admin_panel(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/admin")
        assert "только для администратора" in last_text(ivan)
        await ivan.send("🛠 Админ-панель")
        assert "только для администратора" in last_text(ivan)
        assert await services.admin.groups.get_all()  # данные не тронуты

    run_scenario(services, scenario)


def test_admin_grants_and_revokes_role(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, 1)
        ivan = await register(env, IVAN, 1)
        await ivan.send("/admin")
        assert "только для администратора" in last_text(ivan)

        await admin.send("/admin")
        await admin.click("adm:roles")
        await admin.click("role:grant")
        await admin.send(str(IVAN))
        assert_replied(admin, "теперь администратор")
        await ivan.send("/admin")
        assert "Панель администратора" in last_text(ivan)

        await admin.send("/admin")
        await admin.click("adm:roles")
        await admin.click("role:revoke")
        await admin.send(str(ADMIN))
        assert "Нельзя снять роль у главного администратора" in last_text(admin)
        await admin.send("999999")
        assert "не найден" in last_text(admin)
        await admin.send(str(IVAN))
        assert "снята роль администратора" in last_text(admin)
        await ivan.send("/admin")
        assert "только для администратора" in last_text(ivan)

    run_scenario(services, scenario)


def test_revoked_admin_does_not_get_stuck_in_a_dialog(services) -> None:
    async def scenario(env) -> None:
        admin = await register(env, ADMIN, None)
        ivan = await register(env, IVAN, 1)
        await admin.send("/admin")
        await admin.click("adm:roles")
        await admin.click("role:grant")
        await admin.send(str(IVAN))

        await ivan.send("/admin")
        await ivan.click("adm:groups")
        await ivan.click("grp:add")
        assert await ivan.state().get_state() is not None  # Иван в диалоге добавления группы

        await admin.send("/admin")
        await admin.click("adm:roles")
        await admin.click("role:revoke")
        await admin.send(str(IVAN))

        await ivan.send("Новая группа")
        assert "только для администратора" in last_text(ivan)
        assert await ivan.state().get_state() is None  # диалог закрыт, бот не ждёт ввода
        assert len(await services.admin.groups.get_all()) == 2  # группа не создана

    run_scenario(services, scenario)


# -- сценарий 7: добавление домашнего задания ------------------------------------------


def test_added_homework_is_visible_to_the_group_and_past_dates_are_rejected(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        maria = await register(env, MARIA, 1)
        await ivan.send("/hw_add")
        await ivan.send("Физика")
        await ivan.send("Глава 3, задачи 1–5")
        await ivan.send("18.12.2026")
        assert "Срок не может быть в прошлом — сегодня 19.12.2026" in last_text(ivan)
        await ivan.send("31.02.2027")
        assert "Такой даты не существует" in last_text(ivan)
        await ivan.send("завтра")
        assert "формате ДД.ММ.ГГГГ" in last_text(ivan)
        assert await ivan.state().get_state() is not None  # бот ждёт корректный срок
        assert len(await services.homework.homework.list_active(1)) == 4  # ничего не создано

        await ivan.send("21.12.2026")
        assert_replied(ivan, "✅ Задание добавлено", "#6 Физика — Глава 3, задачи 1–5", "осталось 2 дня")
        assert await ivan.state().get_state() is None

        await maria.send("/hw")  # другому студенту группы задание видно сразу
        assert "#6 Физика — Глава 3, задачи 1–5" in last_text(maria)

    run_scenario(services, scenario)


def test_hw_add_validates_subject_and_description(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/hw_add")
        await ivan.send("   ")
        assert "Предмет не может быть пустым" in last_text(ivan)
        await ivan.send("Физика")
        await ivan.send("x" * 1001)
        assert "Описание слишком длинное" in last_text(ivan)
        await ivan.send("Глава 3")
        assert "Шаг 3 из 3" in last_text(ivan)

    run_scenario(services, scenario)


# -- сценарий 8: сроки, выполнение, удаление, права -------------------------------------


def test_deadlines_are_sorted_with_overdue_marked_first(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/deadlines")
        lines = last_text(ivan).splitlines()
        assert lines[0] == "⏰ Ближайшие сроки — группа ТСПД-201"
        assert lines[2] == (
            "❗ 18.12 — Математическая логика и теория алгоритмов: "
            "Конспект: нормальные алгоритмы Маркова (ПРОСРОЧЕНО на 1 дн.)"
        )
        assert [line[:6] for line in lines[3:]] == ["• 19.1", "• 21.1", "• 24.1"]

    run_scenario(services, scenario)


def test_hw_done_and_hw_del_respect_authorship(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        maria = await register(env, MARIA, 1)
        admin = await register(env, ADMIN, 1)

        await ivan.send("/hw_add")
        for text in ("Физика", "Глава 3", "22.12.2026"):
            await ivan.send(text)

        await maria.send("/hw_done 6")  # чужое задание
        assert "добавили не вы" in last_text(maria)
        await maria.send("/hw_del 6")
        assert "добавили не вы" in last_text(maria)
        assert await services.homework.homework.get(6) is not None

        await ivan.send("/hw_done 6")
        assert "✅ Задание #6 «Физика» отмечено выполненным." in last_text(ivan)
        await ivan.send("/hw_done 6")
        assert "уже отмечено выполненным" in last_text(ivan)
        await ivan.send("/hw")
        assert "#6" not in last_text(ivan)  # выполненные больше не показываются
        await ivan.send("/hw_del 6")
        assert "🗑 Задание #6 «Физика» удалено." in last_text(ivan)
        assert await services.homework.homework.get(6) is None

        await admin.send("/hw_del 1")  # администратор может удалить любое
        assert "удалено" in last_text(admin)

    run_scenario(services, scenario)


def test_hw_done_and_del_report_bad_ids(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/hw_done")
        assert "Нужно указать номер задания" in last_text(ivan)
        await ivan.send("/hw_done abc")
        assert "Нужно указать номер задания" in last_text(ivan)
        await ivan.send("/hw_done 999")
        assert "Задание с id 999 не найдено" in last_text(ivan)
        await ivan.send("/hw_del 0")
        assert "Нужно указать номер задания" in last_text(ivan)
        await ivan.send("/hw_done 2")  # демо-задание добавлено не Иваном
        assert "только автор или администратор" in last_text(ivan)

    run_scenario(services, scenario)


# -- сценарий 10: неправильные команды --------------------------------------------------


def test_unknown_input_gets_hint_and_bot_keeps_working(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        for text in ("привет", "выдай расписание пж", "/takoi-komandy-net"):
            await ivan.send(text)
            reply = last_text(ivan)
            assert "Не понимаю" in reply and "/today" in reply and "/hw_add" in reply and "/help" in reply
            env.assert_handled_by("fallback")
        assert "/admin" not in last_text(ivan)  # студенту админскую команду не подсказываем

        await ivan.send("/today")  # бот продолжает работу
        assert "Расписание на сегодня" in last_text(ivan)
        env.assert_handled_by("cmd_today")

    run_scenario(services, scenario)


def test_fallback_is_the_last_registered_handler(services) -> None:
    dp = get_dispatcher(services)
    assert dp.sub_routers[-1] is common.router  # common подключается последним
    assert common.router.message.handlers[-1].callback is common.fallback


def test_bot_survives_an_unexpected_error(services) -> None:
    async def broken(*args, **kwargs):
        raise RuntimeError("неожиданная ошибка")

    original = services.schedule.day_text

    async def crashing(env) -> None:
        services.schedule.day_text = broken
        ivan = await register(env, IVAN, 1)
        await ivan.send("/today")
        assert "Что-то пошло не так" in last_text(ivan)

    async def recovered(env) -> None:
        # первый сценарий уже зарегистрировал Ивана с группой — повторный /start этого не меняет
        ivan = actor(env, IVAN)
        await ivan.send("/today")
        assert "Расписание на сегодня" in last_text(ivan)

    run_scenario(services, crashing, allow_errors=True)
    services.schedule.day_text = original
    run_scenario(services, recovered)


# -- сценарий 11: смена группы и настройки ---------------------------------------------


def test_group_can_be_changed_in_settings(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/today")
        assert "Группа: ТСПД-201" in last_text(ivan)

        await ivan.send("/settings")
        assert "👥 Группа: ТСПД-201" in last_text(ivan)
        await ivan.click("set:gr")
        assert "Выберите свою группу" in last_text(ivan)
        await ivan.click("grp:pick:2")
        assert "✅ Ваша группа: ТСПД-202" in text_with(ivan, "✅ Ваша группа")

        await ivan.send("/today")
        assert "Группа: ТСПД-202" in last_text(ivan)
        await ivan.send("/hw")
        assert "группа ТСПД-202" in last_text(ivan)

    run_scenario(services, scenario)


def test_reminder_toggle_and_time_change(services) -> None:
    async def scenario(env) -> None:
        services.reminders.start()
        try:
            ivan = await register(env, IVAN, 1)
            assert services.reminders.scheduled_users() == [IVAN]  # включены по умолчанию

            await ivan.send("/settings")
            await ivan.click("set:tg")
            assert "🔔 Напоминания: выключены" in text_with(ivan, "Настройки")
            assert services.reminders.scheduled_users() == []
            await ivan.click("set:tg")
            assert services.reminders.scheduled_users() == [IVAN]

            await ivan.click("set:tm")
            await ivan.send("25:00")
            assert "Не понимаю время" in last_text(ivan)
            await ivan.send("6:45")
            assert "✅ Напоминание будет приходить в 06:45" in last_text(ivan)
            job = services.reminders.scheduler.get_job(f"reminder_{IVAN}")
            assert (job.next_run_time.hour, job.next_run_time.minute) == (6, 45)
            assert "⏰ Время напоминания: 06:45 (часовой пояс Asia/Yekaterinburg)" in last_text(ivan)
        finally:
            await services.reminders.shutdown()

    run_scenario(services, scenario)


# -- диалоги, меню и справка ------------------------------------------------------------


def test_commands_interrupt_dialog_except_help_and_cancel(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/hw_add")
        await ivan.send("Физика")
        assert await ivan.state().get_state() is not None

        await ivan.send("/help")  # справка диалог не прерывает
        assert "Я бот расписания" in last_text(ivan)
        assert await ivan.state().get_state() is not None

        await ivan.click("cancel")
        assert await ivan.state().get_state() is None
        assert "Диалог отменён" in text_with(ivan, "Диалог отменён")

        await ivan.send("/hw_add")
        await ivan.send("Химия")
        await ivan.send("/hw")  # любая другая команда прерывает диалог и выполняется
        assert await ivan.state().get_state() is None
        assert "📚 Домашние задания" in last_text(ivan)
        assert "Химия" not in last_text(ivan)

        await ivan.send("/cancel")
        assert "отменять нечего" in last_text(ivan)

    run_scenario(services, scenario)


def test_help_lists_commands(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        await ivan.send("/help")
        reply = last_text(ivan)
        for command in ("/today", "/tomorrow", "/week", "/date", "/hw", "/hw_add", "/hw_done",
                        "/hw_del", "/deadlines", "/settings", "/help", "/cancel"):
            assert command in reply
        assert "/admin" not in reply

        admin = await register(env, ADMIN, None)
        await admin.send("/help")
        assert "/admin" in last_text(admin)

    run_scenario(services, scenario)


def test_menu_buttons_do_the_same_as_commands(services) -> None:
    async def scenario(env) -> None:
        ivan = await register(env, IVAN, 1)
        for button, expected in (
            (Btn.TODAY, "Расписание на сегодня"),
            (Btn.TOMORROW, "Расписание на завтра"),
            (Btn.WEEK, "Расписание группы ТСПД-201"),
            (Btn.DATE, "Выберите год"),
            (Btn.HW, "Домашние задания — группа ТСПД-201"),
            (Btn.HW_ADD, "Шаг 1 из 3"),
            (Btn.DEADLINES, "Ближайшие сроки"),
            (Btn.SETTINGS, "⚙️ Настройки"),
        ):
            await ivan.send(button)
            assert expected in last_text(ivan), button

    run_scenario(services, scenario)
