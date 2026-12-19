"""Служебные данные inline-кнопок (callback_data). Формат: «префикс:id» либо «префикс:id:значение»."""


class Cb:
    CANCEL = "cancel"

    # Календарь /date — как в предыдущем боте: год → месяц → день
    DATE_HOME = "date_home"
    DATE_NOOP = "date_noop"  # пустая клетка сетки дней
    YEAR = "year_"
    MONTH = "month_"
    DAY = "day_"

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
    GROUP_ASK_DELETE = "grp:del:"
    GROUP_DELETE = "grp:rm:"

    # Пары (id группы или пары после префикса)
    LESSON_ADD = "lsn:add:"
    LESSONS_OF_GROUP = "lsn:group:"
    LESSON_OPEN = "lsn:edit:"
    LESSON_ASK_DELETE = "lsn:del:"
    LESSON_DELETE = "lsn:rm:"
    LESSON_FIELD = "lsn:fld:"  # lsn:fld:<id пары>:<поле>
    LESSON_WEEKDAY = "lsn:wd:"
    LESSON_WEEK = "lsn:wk:"  # 1 / 2 / 0 (обе недели)
    LESSON_PAIR = "lsn:pr:"
    LESSON_TYPE = "lsn:tp:"  # лекция / пз / лб / - (пропустить)
    LESSON_SKIP = "lsn:skip"


def payload(data: str) -> int:
    """Число в конце callback_data: «grp:pick:12» → 12."""
    return int(data.rsplit(":", 1)[1])
