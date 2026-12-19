"""Чиста логіка вільних слотів: без Telegram і без бази даних.

Час усередині модуля зберігається в хвилинах від початку доби, а назовні
передається рядками «ГГ:ХХ».
"""

from __future__ import annotations

from datetime import date, datetime


def to_minutes(hhmm: str) -> int:
    """'10:30' -> 630."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def to_hhmm(minutes: int) -> str:
    """630 -> '10:30'."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def overlaps(start_a: int, duration_a: int, start_b: int, duration_b: int) -> bool:
    """Чи перетинаються проміжки [start, start + duration) у хвилинах."""
    return start_a < start_b + duration_b and start_b < start_a + duration_a


def free_slots(
    day: date,
    duration: int,
    booked: list[tuple[str, int]],
    work_start: str,
    work_end: str,
    step: int,
    breaks: tuple[tuple[str, str], ...] | list = (),
    days_off: tuple[int, ...] | list = (),
    now: datetime | None = None,
    min_notice: int = 0,
) -> list[str]:
    """Повертає вільні години початку для послуги тривалістю `duration` хвилин.

    booked   — уже зайняті записи цього дня: [("10:00", 60), ...]
    breaks   — перерви, наприклад [("13:00", "14:00")]
    days_off — вихідні дні тижня (0 = понеділок, 6 = неділя)
    now      — поточний локальний час; минулі слоти й слоти ближче за
               `min_notice` хвилин не пропонуються
    """
    if day.weekday() in days_off:
        return []

    earliest = None
    if now is not None:
        if day < now.date():
            return []
        if day == now.date():
            earliest = now.hour * 60 + now.minute + min_notice

    busy = [(to_minutes(start), length) for start, length in booked]
    busy += [(to_minutes(a), to_minutes(b) - to_minutes(a)) for a, b in breaks]

    start, end = to_minutes(work_start), to_minutes(work_end)
    result = []
    current = start
    while current + duration <= end:
        in_past = earliest is not None and current < earliest
        if not in_past and not any(overlaps(current, duration, b, d) for b, d in busy):
            result.append(to_hhmm(current))
        current += step
    return result
