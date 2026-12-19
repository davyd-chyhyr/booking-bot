"""Клавіатури бота. Чисті функції: легко перевіряти тестами.

callback_data (ліміт Telegram — 64 байти):
  s:<послуга>                      — обрано послугу
  d:<послуга>:<РРРР-ММ-ДД>         — обрано день
  t:<послуга>:<РРРР-ММ-ДД>:<ГГХХ>  — обрано час
  c:<id запису>                    — скасувати запис
  back:s / back:d:<послуга>        — кроки назад
"""

from __future__ import annotations

from datetime import date

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from config import Settings
from dates import format_day
from db import Booking

BTN_BOOK = "📅 Записатися"
BTN_MY = "📋 Мої записи"


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_BOOK), KeyboardButton(text=BTN_MY)]],
        resize_keyboard=True,
    )


def services_kb(settings: Settings) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{s.name} · {s.duration_minutes} хв", callback_data=f"s:{s.key}")]
        for s in settings.services
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def days_kb(service_key: str, days: list[date], per_row: int = 3) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=format_day(day), callback_data=f"d:{service_key}:{day.isoformat()}")
        for day in days
    ]
    rows = [buttons[i : i + per_row] for i in range(0, len(buttons), per_row)]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back:s")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def times_kb(service_key: str, day: date, times: list[str], per_row: int = 4) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=value, callback_data=f"t:{service_key}:{day.isoformat()}:{value.replace(':', '')}")
        for value in times
    ]
    rows = [buttons[i : i + per_row] for i in range(0, len(buttons), per_row)]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"back:d:{service_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_kb(bookings: list[Booking]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"❌ Скасувати {format_day(b.day)} {b.start}",
                callback_data=f"c:{b.id}",
            )
        ]
        for b in bookings
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def parse_time_code(code: str) -> str | None:
    """'1030' -> '10:30'. Некоректне значення -> None."""
    if len(code) != 4 or not code.isdigit():
        return None
    hours, minutes = int(code[:2]), int(code[2:])
    if hours > 23 or minutes > 59:
        return None
    return f"{hours:02d}:{minutes:02d}"
