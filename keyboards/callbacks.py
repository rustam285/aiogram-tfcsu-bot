"""Префиксы callback_data inline-кнопок: «префикс:id» либо «префикс:id:значение».

Telegram ограничивает callback_data 64 байтами, поэтому вместо сложных структур данные
несут короткий префикс и компактное значение (id, дату или вариант выбора). Callback, не
подошедший ни одному хендлеру (например, оставшийся от прежней версии меню), доходит до
fallback-хендлера stale_callback (handlers/common.py) и получает всплывающее
«Кнопка устарела» вместо трейсбека («грабли» п. 15); существование сущности из id
проверяет сервис: кнопка по удалённой паре даёт готовый текст ошибки, а не
«Кнопку устарела».
"""


class Cb:
    """Префиксы callback_data всех inline-кнопок; форматы значений — project.md, раздел 6.3.

    Хендлеры распознают кнопку по префиксу (F.data == Cb.… или startswith(Cb.…)), поэтому
    у префиксов, несущих id, он заканчивается на «:».
    """

    CANCEL = "cancel"  # «❌ Отмена» — обрабатывается как /cancel (сброс диалога)

    # Календарь /date — как в предыдущем боте: год → месяц → день
    DATE_HOME = "date_home"
    DATE_NOOP = "date_noop"  # пустая клетка сетки дней: нажатие только снимает «часики»
    YEAR = "year_"  # year_<ГГГГ>
    MONTH = "month_"  # month_<ГГГГ>_<М>
    DAY = "day_"  # day_<ГГГГ>_<М>_<Д>

    # Настройки
    SETTINGS_TOGGLE = "set:tg"
    SETTINGS_TIME = "set:tm"
    SETTINGS_GROUP = "set:gr"

    # Панель администратора
    ADMIN_MENU = "adm:menu"
    ADMIN_GROUPS = "adm:groups"
    ADMIN_LESSONS = "adm:lessons"
    ADMIN_ROLES = "adm:roles"
    ROLE_GRANT = "role:grant"
    ROLE_REVOKE = "role:revoke"

    # Группы (id группы после префикса)
    GROUP_ADD = "grp:add"
    GROUP_PICK = "grp:pick:"
    GROUP_RENAME = "grp:rn:"
    # Удаление в два нажатия: del показывает подтверждение (confirm_kb), rm удаляет
    GROUP_ASK_DELETE = "grp:del:"
    GROUP_DELETE = "grp:rm:"

    # Пары (id группы или пары после префикса)
    LESSON_ADD = "lsn:add:"
    LESSONS_OF_GROUP = "lsn:group:"
    LESSON_OPEN = "lsn:edit:"
    # del/rm — как у групп: подтверждение (confirm_kb), затем удаление
    LESSON_ASK_DELETE = "lsn:del:"
    LESSON_DELETE = "lsn:rm:"
    LESSON_FIELD = "lsn:fld:"  # lsn:fld:<id пары>:<поле>
    # Шаги диалога пары (LessonForm): значение шага после префикса
    LESSON_WEEKDAY = "lsn:wd:"  # день недели 1–7
    LESSON_WEEK = "lsn:wk:"  # 1 / 2 / 0 (обе недели)
    LESSON_PAIR = "lsn:pr:"  # номер пары 1–8
    LESSON_TYPE = "lsn:tp:"  # лекция / пз / лб / - (пропустить)
    LESSON_SKIP = "lsn:skip"


def payload(data: str) -> int:
    """Число в конце callback_data: «grp:pick:12» → 12.

    Берёт часть после последнего «:», поэтому подходит и для формата
    «префикс:id:значение» с числовым значением (lsn:wk:0 → 0). ValueError — если после
    последнего «:» не число; собственных кнопок с такими данными у бота нет.
    """
    return int(data.rsplit(":", 1)[1])
