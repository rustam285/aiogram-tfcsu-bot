"""Модуль совместимости compat.py: aiogram импортируется на любой поддерживаемой версии Python.

Тесты загружают conftest.py, а он — compat раньше aiogram, так что проверяем результат.
"""

from typing import Annotated, Union

from aiogram import Bot, Dispatcher
from pydantic import FailFast


def test_fail_fast_is_hashable_so_aiogram_imports() -> None:
    assert hash(FailFast()) == hash(FailFast())  # равные экземпляры — равные хеши
    union = Union[Annotated[list, FailFast()], Annotated[str, FailFast()], Annotated[int, "x"]]
    assert len(union.__args__) == 3  # Union с FailFast строится — именно здесь падал импорт
    assert callable(Bot) and callable(Dispatcher)
