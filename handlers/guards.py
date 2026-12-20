"""Фильтры-зависимости: пускают обновление к хендлеру только при нужных данных пользователя
и передают ему готовые объекты (`user`, `group`).

При невыполнении условия фильтр поднимает NotRegistered / GroupNotSelected (подклассы BotError),
а не возвращает False — иначе обновление дошло бы до fallback, и пользователь получил бы два ответа
(«грабли» п. 2). Исключение ловит on_access_error: пользователь видит подсказку или список групп,
обновление считается обработанным.
"""

from __future__ import annotations

from db.models import Group, User
from handlers.utils import CHOOSE_GROUP, NOT_REGISTERED, Event
from services import Services
from services.exceptions import BotError


class NotRegistered(BotError):
    """Пользователь ещё не нажимал /start — on_access_error покажет подсказку «нажмите /start»."""


class GroupNotSelected(BotError):
    """Пользователь зарегистрирован, но группа не выбрана.

    Проверяется и случай, когда у пользователя остался group_id удалённой группы: get_by_id
    вернёт None. on_access_error открывает список групп.
    """


class Registered:
    """Пользователь уже нажимал /start. Передаёт хендлеру `user`."""

    async def __call__(self, event: Event, user: User | None) -> dict[str, User]:
        """user не заполнен (не нажимал /start) — NotRegistered; иначе {"user": user} в хендлер."""
        if user is None:
            raise NotRegistered(NOT_REGISTERED)
        return {"user": user}


class WithGroup(Registered):
    """Зарегистрирован и выбрал группу. Передаёт хендлеру `group`."""

    async def __call__(  # type: ignore[override]
        self, event: Event, user: User | None, svc: Services
    ) -> dict[str, object]:
        """Registered плюс выбранная группа; иначе GroupNotSelected.

        Группа перечитывается из БД по user.group_id: ссылка могла остаться от удалённой группы.
        Возвращает данные Registered и {"group": group}.
        """
        data = await super().__call__(event, user)
        group: Group | None = None
        if user.group_id is not None:
            group = await svc.schedule.groups.get_by_id(user.group_id)
        if group is None:
            raise GroupNotSelected(CHOOSE_GROUP)
        return {**data, "group": group}
