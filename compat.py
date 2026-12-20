"""Совместимость с Python 3.11: даёт pydantic.FailFast хеш, чтобы aiogram мог импортироваться.

aiogram 3.34 при импорте объединяет в Union аннотации с метаданными pydantic.FailFast.
У FailFast нет хеша, а typing в Python 3.11 не умеет убирать дубли из такого Union,
поэтому без этой правки импорт aiogram падает с «TypeError: unhashable type: 'FailFast'».
В новых версиях Python (проверено на 3.12.10 и 3.13.9) typing справляется и без хеша.

Хеш согласован с равенством: у равных экземпляров FailFast совпадают класс и атрибуты.
Модуль должен быть импортирован раньше aiogram — это делают main.py и conftest.py.
"""

from pydantic import FailFast


def _fail_fast_hash(self: FailFast) -> int:
    """Хеш по классу и значениям полей — тем же, что участвуют в сравнении на равенство."""
    return hash((type(self), tuple(sorted(self.__dict__.items()))))


if FailFast.__hash__ is None:
    FailFast.__hash__ = _fail_fast_hash  # type: ignore[method-assign]
