"""Фильтры-зависимости: пускают обновление к хендлеру только при нужных данных пользователя
и передают ему готовые объекты (`user`, `group`).

Если условия не выполнены, фильтр поднимает BotError: диспетчер покажет пользователю
подсказку (или список групп), и обновление считается обработанным — до fallback оно не доходит.
"""

from __future__ import annotations

from db.models import Group, User
from handlers.utils import CHOOSE_GROUP, NOT_REGISTERED, Event
from services import Services
from services.exceptions import BotError


class NotRegistered(BotError):
    """Пользователь ещё не нажимал /start."""


class GroupNotSelected(BotError):
    """Пользователь зарегистрирован, но группа не выбрана (или была удалена)."""


class Registered:
    """Пользователь уже нажимал /start. Передаёт хендлеру `user`."""

    async def __call__(self, event: Event, user: User | None) -> dict[str, User]:
        if user is None:
            raise NotRegistered(NOT_REGISTERED)
        return {"user": user}


class WithGroup(Registered):
    """Зарегистрирован и выбрал группу. Передаёт хендлеру `group`."""

    async def __call__(  # type: ignore[override]
        self, event: Event, user: User | None, svc: Services
    ) -> dict[str, object]:
        data = await super().__call__(event, user)
        group: Group | None = None
        if user.group_id is not None:
            group = await svc.schedule.groups.get_by_id(user.group_id)
        if group is None:
            raise GroupNotSelected(CHOOSE_GROUP)
        return {**data, "group": group}
