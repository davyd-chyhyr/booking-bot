"""Налаштування: бізнес-параметри з settings.json, секрети з .env."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from slots import to_minutes

KEY_RE = re.compile(r"^[a-z0-9_]{1,16}$")


class ConfigError(Exception):
    """Зрозуміла помилка налаштувань (показується користувачу без traceback)."""


@dataclass(frozen=True)
class Service:
    key: str
    name: str
    duration_minutes: int


@dataclass(frozen=True)
class Settings:
    token: str
    admin_id: int
    db_path: str
    business_name: str
    timezone: str
    work_start: str
    work_end: str
    slot_step_minutes: int
    days_ahead: int
    min_notice_minutes: int
    reminder_hours: int
    max_active_per_user: int
    days_off: tuple[int, ...]
    breaks: tuple[tuple[str, str], ...]
    services: tuple[Service, ...]

    def service(self, key: str) -> Service | None:
        for service in self.services:
            if service.key == key:
                return service
        return None

    def now(self) -> datetime:
        """Поточний локальний час бізнесу (без часового поясу, до хвилини)."""
        return datetime.now(ZoneInfo(self.timezone)).replace(tzinfo=None, second=0, microsecond=0)


def _check_time(value: object, name: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,2}:\d{2}", value):
        raise ConfigError(f"settings.json: «{name}» має бути часом у форматі ГГ:ХХ, зараз {value!r}")
    hours, minutes = to_minutes(value) // 60, to_minutes(value) % 60
    if hours > 24 or minutes > 59:
        raise ConfigError(f"settings.json: «{name}» — неправильний час {value!r}")
    return value


def load_settings(
    path: str | Path = "settings.json",
    *,
    token: str = "",
    admin_id: int = 0,
    db_path: str = "bookings.db",
) -> Settings:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Не знайдено файл налаштувань: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ConfigError(f"settings.json: помилка в JSON (рядок {error.lineno}): {error.msg}") from None

    timezone = raw.get("timezone", "Europe/Kyiv")
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(f"settings.json: невідомий часовий пояс {timezone!r}") from None

    work_start = _check_time(raw.get("work_start", "10:00"), "work_start")
    work_end = _check_time(raw.get("work_end", "19:00"), "work_end")
    if to_minutes(work_start) >= to_minutes(work_end):
        raise ConfigError("settings.json: «work_start» має бути раніше за «work_end»")

    step = int(raw.get("slot_step_minutes", 30))
    if step <= 0:
        raise ConfigError("settings.json: «slot_step_minutes» має бути більшим за 0")

    breaks = []
    for item in raw.get("breaks", []):
        if not isinstance(item, list) or len(item) != 2:
            raise ConfigError("settings.json: кожна перерва — це пара [\"13:00\", \"14:00\"]")
        start, end = _check_time(item[0], "breaks"), _check_time(item[1], "breaks")
        if to_minutes(start) >= to_minutes(end):
            raise ConfigError(f"settings.json: перерва {item} починається не раніше, ніж закінчується")
        breaks.append((start, end))

    days_off = tuple(int(day) for day in raw.get("days_off", []))
    if any(day < 0 or day > 6 for day in days_off):
        raise ConfigError("settings.json: «days_off» — числа від 0 (понеділок) до 6 (неділя)")

    services = []
    seen = set()
    for item in raw.get("services", []):
        key, name, duration = item.get("key", ""), item.get("name", ""), item.get("duration_minutes", 0)
        if not KEY_RE.match(str(key)):
            raise ConfigError(
                f"settings.json: ключ послуги {key!r} має складатися з латинських літер, цифр і _ (до 16 символів)"
            )
        if key in seen:
            raise ConfigError(f"settings.json: ключ послуги {key!r} повторюється")
        if not name or not isinstance(duration, int) or duration <= 0:
            raise ConfigError(f"settings.json: у послуги {key!r} потрібні «name» і додатний «duration_minutes»")
        seen.add(key)
        services.append(Service(key=key, name=name, duration_minutes=duration))
    if not services:
        raise ConfigError("settings.json: додайте хоча б одну послугу в «services»")

    return Settings(
        token=token,
        admin_id=admin_id,
        db_path=db_path,
        business_name=raw.get("business_name", "Запис онлайн"),
        timezone=timezone,
        work_start=work_start,
        work_end=work_end,
        slot_step_minutes=step,
        days_ahead=int(raw.get("days_ahead", 14)),
        min_notice_minutes=int(raw.get("min_notice_minutes", 60)),
        reminder_hours=int(raw.get("reminder_hours", 24)),
        max_active_per_user=int(raw.get("max_active_per_user", 3)),
        days_off=days_off,
        breaks=tuple(breaks),
        services=tuple(services),
    )


def settings_from_env(path: str | Path = "settings.json") -> Settings:
    """Читає .env (BOT_TOKEN, ADMIN_ID) і settings.json."""
    from dotenv import load_dotenv

    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    admin = os.getenv("ADMIN_ID", "").strip()
    if not token:
        raise ConfigError("У файлі .env немає BOT_TOKEN. Створіть бота в @BotFather і впишіть токен.")
    if not admin.isdigit():
        raise ConfigError("У файлі .env немає числового ADMIN_ID. Свій ID покаже @userinfobot.")
    return load_settings(path, token=token, admin_id=int(admin), db_path=os.getenv("DB_PATH", "bookings.db"))
