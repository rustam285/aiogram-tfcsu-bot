"""Работа с текстом: разбивка длинных сообщений и нормализация ввода пользователя."""

from __future__ import annotations

from services.exceptions import ValidationError

# Telegram не принимает сообщение длиннее 4096 символов; режем с запасом
MESSAGE_LIMIT = 4000


def split_message(text: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Делит текст на части не длиннее limit, не разрывая строки.

    Части разделяются по переводам строки, поэтому для текста без аномально длинных
    строк выполняется `"\\n".join(split_message(text)) == text`.
    Строка длиннее лимита (такого в расписании не бывает) режется кусками.
    """
    if len(text) <= limit:
        return [text]

    parts: list[str] = []
    chunk: list[str] = []  # строки, из которых складывается текущая часть
    chunk_len = 0
    last_was_cut = False  # последняя строка была аномально длинной

    for line in text.split("\n"):
        if len(line) > limit:
            if chunk:
                parts.append("\n".join(chunk))
                chunk, chunk_len = [], 0
            parts.extend(line[start : start + limit] for start in range(0, len(line), limit))
            last_was_cut = True
            continue
        if chunk and chunk_len + 1 + len(line) > limit:
            parts.append("\n".join(chunk))
            chunk, chunk_len = [], 0
        chunk_len += len(line) + (1 if chunk else 0)  # разделитель — если строка в части не первая
        chunk.append(line)
        last_was_cut = False

    if chunk or not parts or not last_was_cut:  # пустой chunk в конце — это последний перевод строки
        parts.append("\n".join(chunk))
    return parts


def clean_required(text: str | None, limit: int, what: str, *, keep_lines: bool = False) -> str:
    """Обрезает пробелы и проверяет, что текст непустой и не длиннее limit.

    what — название поля для сообщения об ошибке («Предмет», «Название группы»…).
    keep_lines сохраняет переводы строк (нужно для описаний заданий).
    """
    value = (text or "").strip() if keep_lines else " ".join((text or "").split())
    if not value:
        raise ValidationError(f"{what} не может быть пустым. Попробуйте ещё раз.")
    if len(value) > limit:
        raise ValidationError(
            f"{what} слишком длинное — не больше {limit} символов (сейчас {len(value)})."
        )
    return value


def clean_optional(text: str | None, limit: int, what: str) -> str | None:
    """Как clean_required, но пустой текст допустим — превращается в None."""
    value = " ".join((text or "").split())
    if not value:
        return None
    if len(value) > limit:
        raise ValidationError(
            f"{what} слишком длинное — не больше {limit} символов (сейчас {len(value)})."
        )
    return value


def one_line(text: str) -> str:
    """Схлопывает переводы строк — для строк вида «предмет: описание»."""
    return " ".join(text.split())
