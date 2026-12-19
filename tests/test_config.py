"""Конфигурация: значения берутся только из .env и проверяются при запуске (раздел 7 ТЗ)."""

from pathlib import Path

import pytest

import config
from config import BASE_DIR, ConfigError, load_settings, parse_hhmm

ENV_NAMES = ("BOT_TOKEN", "ADMIN_ID", "TIMEZONE", "DB_PATH", "DEFAULT_REMINDER_TIME")


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Подменяет .env пустым файлом во временной папке и чистит переменные окружения."""
    path = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", path)
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return path


def write_env(path: Path, **values: str) -> None:
    path.write_text(
        "".join(f"{name}={value}\n" for name, value in values.items()), encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [("07:00", (7, 0)), ("7:30", (7, 30)), (" 23:59 ", (23, 59)), ("0:00", (0, 0)), ("00:05", (0, 5))],
)
def test_parse_hhmm_valid(text: str, expected: tuple[int, int]) -> None:
    assert parse_hhmm(text) == expected


@pytest.mark.parametrize("text", ["24:00", "12:60", "7", "7:3", "07:00:00", "abc", "", "07.00"])
def test_parse_hhmm_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        parse_hhmm(text)


def test_import_has_no_side_effects() -> None:
    """`import main` не требует ни .env, ни токена: Bot создаётся только внутри main()."""
    import main  # noqa: F401

    assert not hasattr(main, "bot")


def test_full_env_is_read(env_file: Path) -> None:
    write_env(
        env_file,
        BOT_TOKEN="1234567890:AAbbccdd",
        ADMIN_ID="42",
        TIMEZONE="Europe/Moscow",
        DB_PATH="data/custom.db",
        DEFAULT_REMINDER_TIME="06:30",
    )
    settings = load_settings()
    assert settings.bot_token == "1234567890:AAbbccdd"
    assert settings.admin_id == 42
    assert settings.timezone.key == "Europe/Moscow"
    assert settings.db_path == BASE_DIR / "data" / "custom.db"  # относительный путь — от папки проекта
    assert settings.default_reminder_time == "06:30"


def test_defaults_are_applied(env_file: Path) -> None:
    write_env(env_file, BOT_TOKEN="1234567890:AAbbccdd", ADMIN_ID="42")
    settings = load_settings()
    assert settings.timezone.key == "Asia/Yekaterinburg"
    assert settings.db_path == BASE_DIR / "data" / "bot.db"
    assert settings.default_reminder_time == "07:00"


def test_absolute_db_path_is_kept(env_file: Path, tmp_path: Path) -> None:
    write_env(env_file, BOT_TOKEN="1234567890:AAbbccdd", ADMIN_ID="42", DB_PATH=str(tmp_path / "x.db"))
    assert load_settings().db_path == tmp_path / "x.db"


def test_default_time_is_normalized(env_file: Path) -> None:
    write_env(env_file, BOT_TOKEN="1234567890:AAbbccdd", ADMIN_ID="42", DEFAULT_REMINDER_TIME="7:05")
    assert load_settings().default_reminder_time == "07:05"


@pytest.mark.parametrize(
    ("values", "message_part"),
    [
        ({}, "BOT_TOKEN"),
        ({"BOT_TOKEN": "not-a-token"}, "BOT_TOKEN"),
        ({"BOT_TOKEN": "1234567890:AAbbccdd"}, "ADMIN_ID"),
        ({"BOT_TOKEN": "1234567890:AAbbccdd", "ADMIN_ID": "@admin"}, "ADMIN_ID"),
        ({"BOT_TOKEN": "1234567890:AAbbccdd", "ADMIN_ID": "1", "TIMEZONE": "Mars/Olympus"}, "TIMEZONE"),
        (
            {
                "BOT_TOKEN": "1234567890:AAbbccdd",
                "ADMIN_ID": "1",
                "DEFAULT_REMINDER_TIME": "25:00",
            },
            "DEFAULT_REMINDER_TIME",
        ),
    ],
)
def test_invalid_env_is_reported(env_file: Path, values: dict[str, str], message_part: str) -> None:
    write_env(env_file, **values)
    with pytest.raises(ConfigError, match=message_part):
        load_settings()
