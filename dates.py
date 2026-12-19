"""Розбір і форматування дат для команд і повідомлень."""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta

WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]


def format_day(day: date) -> str:
    """Пн, 21.12"""
    return f"{WEEKDAYS[day.weekday()]}, {day:%d.%m}"


def format_day_long(day: date) -> str:
    """Пн, 21.12.2026"""
    return f"{WEEKDAYS[day.weekday()]}, {day:%d.%m.%Y}"


def parse_day(text: str | None, today: date) -> date | None:
    """Розуміє: сьогодні, завтра, ДД.ММ, ДД.ММ.РРРР, РРРР-ММ-ДД. Інакше None."""
    if not text:
        return today
    value = text.strip().lower()
    if value in ("сьогодні", "today"):
        return today
    if value in ("завтра", "tomorrow"):
        return today + timedelta(days=1)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    match = re.fullmatch(r"(\d{1,2})\.(\d{1,2})", value)
    if match:
        try:
            return date(today.year, int(match.group(2)), int(match.group(1)))
        except ValueError:
            return None
    return None


def parse_month(text: str | None, today: date) -> tuple[date, date] | None:
    """'2026-12' -> (перший день, останній день). Без аргументу — поточний місяць."""
    if not text:
        year, month = today.year, today.month
    else:
        match = re.fullmatch(r"(\d{4})-(\d{1,2})", text.strip())
        if not match:
            return None
        year, month = int(match.group(1)), int(match.group(2))
        if not 1 <= month <= 12:
            return None
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)
