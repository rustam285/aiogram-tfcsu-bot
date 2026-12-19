"""Ошибки бизнес-логики: хендлеры ловят BotError и показывают его текст пользователю."""

from __future__ import annotations

from typing import TypeVar

_T = TypeVar("_T")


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
