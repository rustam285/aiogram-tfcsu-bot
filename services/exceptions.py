"""Ошибки бизнес-логики: хендлеры ловят BotError и показывают его текст пользователю."""

from __future__ import annotations

from typing import TypeVar

_T = TypeVar("_T")


# Проверки доступа — исключения, а не фильтры с ответом: фильтр, который сам ответил
# и вернул False, доводит обновление до fallback, и пользователь получает два ответа.
# NotRegistered / GroupNotSelected (подклассы BotError из handlers/guards.py),
# их ловит on_access_error. Кнопка от старого меню даёт BotError или «Кнопка устарела»
# (stale_callback) — с понятным текстом, а не трейсбек.
class BotError(Exception):
    """Базовая ошибка: её текст предназначен пользователю (без трейсбека)."""


class ValidationError(BotError):
    """Некорректный ввод: неверная дата, пустой предмет и т. п."""


class NotFoundError(BotError):
    """Объект не найден (задание, группа, пара, пользователь)."""


class PermissionDeniedError(BotError):
    """Недостаточно прав."""


class AlreadyExistsError(BotError):
    """Например, группа с таким названием уже есть."""


def expect_found(value: _T | None, message: str) -> _T:
    """Возвращает объект, либо поднимает NotFoundError — для строк, которые исчезли из БД."""
    if value is None:
        raise NotFoundError(message)
    return value
