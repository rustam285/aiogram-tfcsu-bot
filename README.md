# Расписание и домашние задания ЧелГУ — Telegram-бот

Бот для студентов Троицкого филиала ЧелГУ: расписание группы на сегодня/завтра/неделю/любую дату,
домашние задания и сроки сдачи, утренние напоминания. Расписание ведёт администратор через диалоги
с ботом, студенты выбирают группу при первом запуске.

Реализовано по `TZ_schedule_bot.md` (задание №11 «VK/Telegram-бот для расписания»).
Стек: Python 3.11+, aiogram 3.34 (long polling), SQLite через aiosqlite, APScheduler, pytest.

Репозиторий: <https://github.com/rustam285/aiogram-tfcsu-bot>.
Снимок архитектуры и кодовой базы для стороннего ИИ-ассистента — `project.md`.

---

## 1. Быстрый старт

1. Установить Python 3.11+ (галочка **Add python.exe to PATH** при установке).
2. Создать бота у [@BotFather](https://t.me/BotFather): `/newbot`, затем `/token`.
3. В папке проекта скопировать `.env.example` в `.env` и заполнить `BOT_TOKEN` и `ADMIN_ID`
   (свой Telegram ID подскажет [@userinfobot](https://t.me/userinfobot)).
4. Запустить **`start.bat`** двойным кликом.

Скрипт сам найдёт Python, создаст виртуальное окружение `venv`, поставит зависимости из
`requirements.txt` (нужен интернет, только при первом запуске) и запустит бота.
Чтобы переустановить зависимости (например, после изменения `requirements.txt`), удалите
папку `venv` — при следующем запуске она будет создана заново.
В консоли и в файле `logs/bot.log` виден журнал работы. Остановка — `Ctrl+C` или закрытие окна.
Если после `Ctrl+C` консоль спросит «Завершить выполнение пакетного файла? (Y/N)» — нажмите `Y`.
Код выхода `start.bat` совпадает с кодом выхода бота (0 — успешная остановка).

Ручной запуск (если окружение уже создано):

```bat
venv\Scripts\python.exe main.py
```

При первом старте база `data/bot.db` создаётся автоматически и заполняется демо-данными
(раздел 6), так что бот работоспособен сразу, без ручного ввода.

## 2. Настройка `.env`

| Переменная | Обязательно | По умолчанию | Назначение |
|---|---|---|---|
| `BOT_TOKEN` | да | — | Токен бота от @BotFather |
| `ADMIN_ID` | да | — | Telegram ID главного администратора |
| `TIMEZONE` | нет | `Asia/Yekaterinburg` | Часовой пояс дат и напоминаний |
| `DB_PATH` | нет | `data/bot.db` | Файл SQLite (относительный путь — от папки проекта) |
| `DEFAULT_REMINDER_TIME` | нет | `07:00` | Время напоминания для новых пользователей |

Ошибки в `.env` (нет токена, неверный ID, неизвестный пояс) выводятся понятным сообщением
при запуске — бот не падает с трейсбеком. Токен в коде нигде не хранится; `.env` добавлен
в `.gitignore`.

## 3. Команды

| Команда | Действие |
|---|---|
| `/start` | Регистрация, приветствие, главное меню; если группа не выбрана — выбор группы |
| `/today`, `/tomorrow` | Расписание на сегодня / завтра с учётом чётности недели |
| `/week` | Расписание на учебную неделю (пн–сб) |
| `/date` | Расписание на любую дату — inline-календарь: год → месяц → день |
| `/hw` | Домашние задания группы: предмет, описание, срок, «осталось N дн.» / «ПРОСРОЧЕНО» |
| `/hw_add` | Добавить задание (диалог: предмет → описание → срок ДД.ММ.ГГГГ) |
| `/hw_done <id>` | Отметить задание выполненным (автор или администратор) |
| `/hw_del <id>` | Удалить задание (автор или администратор) |
| `/deadlines` | Ближайшие сроки по возрастанию, просроченные выделены первыми |
| `/settings` | Смена группы, включение/выключение и время напоминаний |
| `/help` | Справка |
| `/cancel` | Прервать начатый диалог (или кнопка «❌ Отмена») |
| `/admin` | Панель администратора: «Группы», «Расписание», «Роли» |

Те же действия вынесены на reply-клавиатуру (меню внизу экрана); у администратора в меню
дополнительно есть кнопка «🛠 Админ-панель». Любая команда прерывает текущий диалог
(кроме `/help` — справку можно открыть, не теряя введённое).

**Диалог добавления пары** (`/admin` → «Расписание» → группа → «➕ Добавить пару»):
группа → день недели → неделя (1 / 2 / обе) → номер пары → предмет → тип (лекция / пз / лб /
пропустить) → аудитория (можно пропустить) → преподаватель (можно пропустить).
Шаги-выборы принимают и кнопки, и текст («пн», «обе», «3», «лб», «пропустить»).

## 4. Структура каталогов

```
Расписание-бот ЧелГУ (aiogram)/
├── main.py                 точка входа: Bot создаётся только внутри run(), после проверки .env
├── dispatcher.py           сборка диспетчера: middlewares, порядок роутеров, обработка ошибок
├── config.py               чтение и проверка .env
├── states.py               состояния FSM-диалогов
├── logging_setup.py        логирование в консоль и logs/bot.log
├── compat.py               совместимость с Python 3.11 при импорте aiogram (раздел 9, п. 18)
├── start.bat               запуск двойным кликом (venv + pip + бот)
├── run_tests.bat           прогон pytest
├── requirements.txt        зависимости с зафиксированными версиями
├── .env.example            шаблон конфигурации
├── conftest.py             приспособления pytest (в корне — чтобы работал `import services`)
├── pytest.ini              настройки pytest
├── .gitignore              что не попадает в репозиторий (.env, venv/, data/, logs/)
├── .gitattributes          окончания строк .bat-файлов при клонировании
├── README.md               инструкция, карта соответствия ТЗ, принятые решения
├── project.md              снимок архитектуры и кодовой базы для ИИ-ассистента
├── db/
│   ├── database.py         подключение aiosqlite (WAL, busy_timeout), схема БД
│   ├── models.py           Group, User, Lesson, Homework
│   ├── repository.py       репозитории: группы, пользователи, пары, задания
│   └── seed.py             демо-данные
├── services/               бизнес-логика
│   ├── schedule.py         времена пар, чётность недели, форматирование расписания
│   ├── homework.py         срок ДД.ММ.ГГГГ, пометки, права на задания
│   ├── users.py            регистрация, группа, настройки напоминаний
│   ├── admin.py            группы, пары, роли
│   ├── reminders.py        APScheduler: восстановление заданий из БД, отправка
│   ├── texts.py            разбивка длинных сообщений, нормализация ввода
│   └── exceptions.py       ошибки с текстом для пользователя
├── handlers/               тонкие хендлеры
│   ├── common.py           /start, /help, /cancel, выбор группы, fallback
│   ├── student.py          /today, /tomorrow, /week, /date, /settings
│   ├── homework.py         /hw, /hw_add, /hw_done, /hw_del, /deadlines
│   ├── admin.py            /admin
│   ├── guards.py           фильтры: «зарегистрирован», «группа выбрана»
│   └── utils.py            ответы пользователю, начало диалога
├── keyboards/
│   ├── reply.py            главное меню
│   ├── inline.py           inline-клавиатуры (календарь, панель админа, шаги диалогов)
│   └── callbacks.py        callback_data кнопок
└── tests/                  pytest
```

Поток данных: `handlers` → `services` → `db`. Хендлеры не содержат бизнес-логики: они берут
готовые тексты у сервисов и отправляют их пользователю. Ошибки бизнес-логики (`BotError`)
ловятся централизованно в `dispatcher.py` и показываются пользователю без трейсбека.

**Порядок роутеров** (`dispatcher.py: create_dispatcher`): `common.system_router` (`/help`,
`/cancel` — работают на любом шаге диалога) → `admin` → `homework` → `student` →
`common.router`. Последним подключается `common.router`, поэтому его fallback-хендлер
срабатывает только если обновление не подошло ни одному другому хендлеру.

## 5. Тесты

```bat
run_tests.bat
```
или `venv\Scripts\python.exe -m pytest`. Тестам не нужны ни сеть, ни токен; код выхода — 0,
если все тесты прошли. Набор проверен на Python 3.11.0, 3.12.10 и 3.13.9.

| Файл | Что проверяет |
|---|---|
| `test_week.py` | Чётность недели, начало учебного года, чередование |
| `test_schedule.py` | Время пар, форматирование дня и недели, выборка по чётности |
| `test_homework.py` | Срок ДД.ММ.ГГГГ (включая прошедшие даты), пометки, списки |
| `test_homework_service.py` | Общие задания группы, права автора/администратора |
| `test_admin_service.py` | Группы, пары, роли: проверки ввода |
| `test_reminders.py` | Текст напоминания, планировщик по данным из БД, блокировка бота |
| `test_database.py` | WAL, каскадное удаление, репозитории, демо-данные |
| `test_texts.py` | Разбивка длинных сообщений, нормализация ввода |
| `test_config.py` | Чтение и проверка `.env`, формат ЧЧ:ММ |
| `test_bot_flows.py` | Сценарии приёмки целиком — через настоящий Dispatcher на «fake Telegram» |
| `test_main.py` | Точка входа `main.run()`: меню команд, long polling, запуск и корректная остановка напоминаний |
| `test_compat.py` | aiogram импортируется на Python 3.11 (`compat.py`) |

Сценарии в `test_bot_flows.py` прогоняют настоящие хендлеры, фильтры, FSM и middleware:
`aiogram.test` подменяет только сеть. В `test_main.py` тот же приём проверяет запуск
и остановку всего бота.

## 6. Демо-данные

Создаются автоматически, если в базе нет ни одной группы:

* группы **ТСПД-201** и **ТСПД-202**;
* полное расписание ТСПД-201 на обе недели — из словаря `week_schedule` предыдущего бота
  (неделя I → `week_number = 1`, неделя II → `2`), 28 пар;
* небольшое расписание ТСПД-202 (8 пар, в том числе две «на обеих неделях») — чтобы наглядно
  сравнивать группы; преподаватели там вымышленные;
* 5 домашних заданий со сроками относительно дня создания базы: просроченное (−1 день),
  на сегодня, +2 дня (два задания), +5 дней.

Сбросить демо-данные (полезно перед показом, чтобы сроки снова были «свежими»):

```bat
venv\Scripts\python.exe -m db.seed --reset
```

`--reset` удаляет **все** данные базы: группы, пары, задания и пользователей.
Без флага команда создаёт демо-данные, только если база пуста.

## 7. Карта соответствия требованиям (раздел 6 ТЗ)

| № | Требование | Где реализовано |
|---|---|---|
| 1 | `/start`: регистрация, приветствие, меню, выбор группы | `handlers/common.py: cmd_start`, `start_text`; `services/users.py: UserService.register`; `db/repository.py: UserRepository.upsert`; `handlers/utils.py: show_group_choice`; `handlers/common.py: on_group_pick` |
| 2 | Группы в БД; без группы бот предлагает выбрать | `db/` (таблица `groups`); `handlers/guards.py: WithGroup`; `dispatcher.py: on_access_error` |
| 3 | Смена группы через `/settings` | `handlers/student.py: cmd_settings`, `settings_group`; `handlers/common.py: on_group_pick` |
| 4 | `/today`, `/tomorrow` | `handlers/student.py: cmd_today`, `cmd_tomorrow`; `services/schedule.py: ScheduleService.day_text`, `format_day`, `format_lesson` |
| 5 | `/date` — inline-календарь год → месяц → день | `handlers/student.py: cmd_date`, `cal_home`, `cal_year`, `cal_month`, `cal_day`; `keyboards/inline.py: years_kb`, `months_kb`, `days_kb` |
| 6 | `/week` | `handlers/student.py: cmd_week`; `services/schedule.py: ScheduleService.week_text`, `format_week`, `week_days` |
| 7 | Время пары по номеру (не в БД) | `services/schedule.py: PAIR_TIMES`, `format_lesson` |
| 8 | Чётность недели; `week_number = NULL` — обе недели | `services/schedule.py: academic_year_start`, `week_number`, `lessons_for`; `db/repository.py: LessonRepository.list_for_day` |
| 9 | `/hw` | `handlers/homework.py: cmd_hw`; `services/homework.py: HomeworkService.list_text`, `format_homework_list`, `due_label` |
| 10 | `/hw_add` — FSM, срок не в прошлом | `handlers/homework.py: cmd_hw_add`, `hw_subject`, `hw_description`, `hw_due_date`; `states.py: HwForm`; `services/homework.py: parse_due_date`, `HomeworkService.add` |
| 11 | `/deadlines` | `handlers/homework.py: cmd_deadlines`; `services/homework.py: format_deadlines`; `db/repository.py: HomeworkRepository.list_active` (`ORDER BY due_date`) |
| 12 | `/hw_done <id>` | `handlers/homework.py: cmd_hw_done`; `services/homework.py: HomeworkService.mark_done`, `_get_editable` |
| 13 | `/hw_del <id>` | `handlers/homework.py: cmd_hw_del`; `services/homework.py: HomeworkService.delete` |
| 14 | Дружелюбные ошибки без трейсбеков | `dispatcher.py: on_access_error`, `on_bot_error`, `on_unexpected_error`; `services/exceptions.py` |
| 15 | `/admin` — меню | `handlers/admin.py: cmd_admin`, `admin_menu`; `keyboards/inline.py: admin_menu_kb` |
| 16 | Группы: добавить, переименовать, удалить с подтверждением | `handlers/admin.py: admin_groups`, `group_add`, `group_name_input`, `group_rename`, `group_new_name_input`, `group_ask_delete`, `group_delete`; `services/admin.py: AdminService.create_group`, `rename_group`, `delete_group`; каскад — `db/database.py` (`ON DELETE CASCADE`) |
| 17 | Расписание: FSM-добавление, список, редактирование, удаление | `handlers/admin.py: lesson_add`, `_step`, `lesson_*_step`, `lesson_edit_field`, `lesson_open`, `lesson_ask_delete`, `lesson_delete`; `states.py: LessonForm`; `services/admin.py: AdminService.add_lesson`, `update_lesson`, `delete_lesson` |
| 18 | Роли по Telegram ID | `handlers/admin.py: admin_roles`, `role_grant`, `role_grant_input`, `role_revoke`, `role_revoke_input`; `states.py: RoleForm`; `services/admin.py: AdminService.grant_admin`, `revoke_admin` |
| 19 | Утреннее напоминание | `services/reminders.py: ReminderService.send`, `build_reminder`; `services/homework.py: HomeworkService.due_soon_text` |
| 20 | Включены по умолчанию; `/settings` | `db/database.py` (`reminders_enabled` по умолчанию 1); `config.py: DEFAULT_REMINDER_TIME`; `handlers/student.py: cmd_settings`, `settings_toggle`, `settings_time`, `settings_time_input`; `config.py: parse_hhmm` |
| 21 | Восстановление напоминаний из БД при старте | `main.py: run` → `ReminderService.restore_all`; `services/reminders.py: restore_all`, `_schedule` |
| 22 | `/help` | `handlers/common.py: cmd_help`, `help_text`, `commands_text` |
| 23 | Неправильные команды — подсказка; fallback последним | `handlers/common.py: fallback` (последний хендлер `common.router`, роутер подключается последним — `dispatcher.py: create_dispatcher`); `stale_callback` |
| 24 | Разбивка длинных сообщений | `services/texts.py: split_message`; `handlers/utils.py: answer_long` |
| 25 | Логирование в консоль и `logs/bot.log` | `logging_setup.py: setup_logging`; журнал входящих сообщений — `dispatcher.py: load_user` |

Нефункциональные требования (раздел 7): `start.bat` (шаблон лабораторной «Мониторинг торговых
точек»), секреты только в `.env`, слоистая структура, WAL и `busy_timeout = 10000 мс`
(`db/database.py`), FSM на `MemoryStorage` (создаётся в `dispatcher.py`), русские тексты,
зафиксированные версии в `requirements.txt`.

## 8. Сценарии приёмки (раздел 10 ТЗ)

| № | Сценарий | Как проверен |
|---|---|---|
| 1 | `start.bat` запускается двойным кликом | Запуск `main.run()` без сети — `test_main.py::test_run_starts_polling_reminders_and_stops_cleanly`; двойной клик и связь с Telegram — **проверяется вручную** (нужен реальный токен) |
| 2 | Новый пользователь: `/start`, выбор группы | `test_bot_flows.py::test_start_registers_user_and_offers_group_choice`, `::test_after_group_choice_commands_work_without_asking_again` |
| 3 | `/today`: пары или «Занятий нет» | `::test_today_shows_pairs_and_reports_empty_day`, `::test_tomorrow` |
| 4 | Разные группы; чётность недели на соседних датах | `::test_groups_see_different_schedules_and_weeks_alternate` |
| 5 | `/date`: год/месяц/день | `::test_date_picker_returns_schedule_for_chosen_day` |
| 6 | Администратор добавляет, редактирует, удаляет пару | `::test_admin_adds_edits_and_deletes_pair`, `::test_lesson_dialog_accepts_typed_answers_and_rejects_garbage` |
| 7 | ДЗ видно группе; прошлое в сроке отклоняется | `::test_added_homework_is_visible_to_the_group_and_past_dates_are_rejected` |
| 8 | `/deadlines`, `/hw_done`, `/hw_del`, чужое задание | `::test_deadlines_are_sorted_with_overdue_marked_first`, `::test_hw_done_and_hw_del_respect_authorship` |
| 9 | Напоминание в назначенное время; настройки переживают перезапуск | **Приход по часам — вручную**; текст, доставка и восстановление после «перезапуска» — `test_reminders.py::test_reminder_is_delivered_and_survives_restart`, `::test_restore_all_rebuilds_jobs_from_database` |
| 10 | Произвольный текст → подсказка, бот продолжает работу | `::test_unknown_input_gets_hint_and_bot_keeps_working`, `::test_bot_survives_an_unexpected_error` |
| 11 | Смена группы в `/settings` | `::test_group_can_be_changed_in_settings` |
| 12 | `python -m pytest` — всё зелёное | весь набор `tests/` |

Для сценария 9: поставьте в `/settings` время на 1–2 минуты вперёд — напоминание придёт
в указанное время. Затем перезапустите бота: время и включённое состояние сохранятся.

## 9. Принятые решения

Там, где ТЗ допускал варианты, выбрано простейшее решение по букве ТЗ.

1. **Демо-данные создаются при первом старте**, если база пуста, — иначе для демонстрации
   «без ручного ввода» понадобилась бы отдельная команда. Той же логикой обладает
   `python -m db.seed [--reset]`.
2. **Расписание ТСПД-202 — демонстрационное** (8 пар). ТЗ требует расписание только для
   ТСПД-201, но без пар у второй группы нельзя показать сценарий 4 («разные группы видят
   разное расписание»). Преподаватели в нём вымышленные.
3. **Перенос данных из предыдущего бота**: ведущие `*` в названиях предметов не переносятся
   (это пометка источника, не часть названия), «лз» записан как «лекция», время пар не
   хранится — берётся из константы по номеру.
4. **У демо-заданий нет автора** (`created_by = NULL`), поэтому отметить или удалить их может
   только администратор. Задания, добавленные студентами, меняют их автор и администратор.
5. **Формула чётности недели повторяет сайт расписания буквально**:
   `((ISO-неделя дня − ISO-неделя начала учебного года) % 2) + 1`. У формулы есть особенность:
   в учебном году, когда в ISO-год попадает 53 недели (2026/27 и 2032/33), последняя неделя
   декабря и первая неделя января получают одинаковый номер. Бот ведёт себя так же, как сайт,
   — это зафиксировано тестом `test_iso_week_53_quirk_is_kept_as_on_the_site`. Если нужна
   строгая смена чётности каждую неделю, замените тело `week_number` в `services/schedule.py`:
   ```python
   monday = day - timedelta(days=day.weekday())
   start = academic_year_start(day)
   start_monday = start - timedelta(days=start.weekday())
   return ((monday - start_monday).days // 7) % 2 + 1
   ```
6. **Начало учебного года считается от запрошенной даты**, а не от «сегодня» (на сайте — от
   «сегодня»). Для дат текущего учебного года результат тот же, а `/date` корректно работает
   и на границе учебных лет.
7. **`/week` показывает пн–сб**. Воскресенье добавляется, только если на эту неделю есть пара
   в воскресенье (администратор может задать день недели «вс»).
8. **Даты выводятся как ДД.ММ**; если год даты отличается от текущего — ДД.ММ.ГГГГ.
9. **Срок в `/hw_add`** принимается в формате ДД.ММ.ГГГГ; для удобства допускаются 1–2 цифры
   в дне и месяце и разделители `.` `/` `-`. Прошедшая дата, несуществующая дата и неверный
   формат дают понятное сообщение, бот остаётся на шаге срока.
10. **Напоминание содержит задания со сроком сегодня/завтра**, как в ТЗ; просроченные в него
    не входят (они видны в `/hw` и `/deadlines`).
11. **Любая команда прерывает диалог** и сразу выполняется; `/help` диалог сохраняет.
    `/cancel` и кнопка «❌ Отмена» закрывают диалог.
12. **Удаление группы** каскадно удаляет её пары и задания, а студенты группы выбирают новую
    при следующей команде.
13. **Главный администратор (`ADMIN_ID`)** получает роль при каждом `/start`; снять её через
    панель нельзя, чтобы бот не остался без администратора.
14. **Бот отвечает только в личных сообщениях** — в группах команды не обрабатываются.
15. **Обновления обрабатываются по очереди** (`handle_as_tasks=False`): диалоги не зависят от
    того, в каком порядке Telegram доставит подряд идущие сообщения.
16. **`tzdata` добавлен в зависимости**: на Windows базе часовых поясов `zoneinfo` нужна
    эта библиотека. `pytest` включён в `requirements.txt`, чтобы тесты запускались в том же
    окружении, что и бот.
17. **Ошибки показываются пользователю текстом**: ожидаемые (неверный id, нет прав, прошлое
    в сроке) — через `on_bot_error`; непредвиденные записываются в лог с трейсбеком, а
    пользователь получает извинение, и бот продолжает работать.
18. **Python 3.11 поддерживается через `compat.py`.** aiogram 3.34 объявляет поддержку
    Python ≥ 3.11, но на 3.11 сам не импортируется: при импорте он объединяет в `Union`
    аннотации с метаданными `pydantic.FailFast`, у которого нет хеша, а `typing` в 3.11
    не умеет убирать дубли из такого `Union` (`TypeError: unhashable type: 'FailFast'`;
    на 3.12.10 и 3.13.9 импортируется нормально, исправленного релиза aiogram пока нет).
    `compat.py` даёт `FailFast` хеш, согласованный с равенством, и должен быть импортирован
    раньше aiogram — это сделано в `main.py` и `conftest.py`. По той же причине в
    `pytest.ini` отключена автозагрузка pytest-плагина `aiogram.test` (`-p no:aiogram`):
    его фикстуры не используются, а плагин импортировал бы aiogram раньше `conftest.py`.
    Если запускать модули проекта не через `main.py` и не через pytest, а Python у вас 3.11 —
    сначала выполните `import compat`.
