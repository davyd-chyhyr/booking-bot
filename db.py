"""Робота з SQLite: таблиця записів."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from slots import overlaps, to_minutes

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    user_name    TEXT    NOT NULL,
    username     TEXT,
    service_key  TEXT    NOT NULL,
    service_name TEXT    NOT NULL,
    day          TEXT    NOT NULL,          -- ГГГГ-ММ-ДД
    start        TEXT    NOT NULL,          -- ГГ:ХХ
    duration     INTEGER NOT NULL,          -- хвилини
    status       TEXT    NOT NULL DEFAULT 'active',  -- active | cancelled
    reminded     INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_day ON bookings(day, status);
CREATE INDEX IF NOT EXISTS idx_bookings_user ON bookings(user_id, status);
"""


@dataclass(frozen=True)
class Booking:
    id: int
    user_id: int
    user_name: str
    username: str | None
    service_key: str
    service_name: str
    day: date
    start: str
    duration: int
    status: str
    reminded: bool

    @property
    def starts_at(self) -> datetime:
        minutes = to_minutes(self.start)
        return datetime(self.day.year, self.day.month, self.day.day, minutes // 60, minutes % 60)


class SlotTaken(Exception):
    """Слот уже зайнятий іншим записом."""


def _row_to_booking(row: sqlite3.Row) -> Booking:
    return Booking(
        id=row["id"],
        user_id=row["user_id"],
        user_name=row["user_name"],
        username=row["username"],
        service_key=row["service_key"],
        service_name=row["service_name"],
        day=date.fromisoformat(row["day"]),
        start=row["start"],
        duration=row["duration"],
        status=row["status"],
        reminded=bool(row["reminded"]),
    )


class Database:
    def __init__(self, path: str = "bookings.db") -> None:
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ---------- читання ----------

    def booked_on(self, day: date) -> list[tuple[str, int]]:
        """Зайняті проміжки дня: [(«10:00», 60), ...]."""
        rows = self.conn.execute(
            "SELECT start, duration FROM bookings WHERE day = ? AND status = 'active'",
            (day.isoformat(),),
        ).fetchall()
        return [(row["start"], row["duration"]) for row in rows]

    def get(self, booking_id: int) -> Booking | None:
        row = self.conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return _row_to_booking(row) if row else None

    def active_for_user(self, user_id: int, since: date) -> list[Booking]:
        rows = self.conn.execute(
            "SELECT * FROM bookings WHERE user_id = ? AND status = 'active' AND day >= ? "
            "ORDER BY day, start",
            (user_id, since.isoformat()),
        ).fetchall()
        return [_row_to_booking(row) for row in rows]

    def schedule(self, first: date, last: date, include_cancelled: bool = False) -> list[Booking]:
        query = "SELECT * FROM bookings WHERE day BETWEEN ? AND ?"
        if not include_cancelled:
            query += " AND status = 'active'"
        query += " ORDER BY day, start"
        rows = self.conn.execute(query, (first.isoformat(), last.isoformat())).fetchall()
        return [_row_to_booking(row) for row in rows]

    def pending_reminders(self, until: date) -> list[Booking]:
        """Активні записи без нагадування до вказаної дати включно."""
        rows = self.conn.execute(
            "SELECT * FROM bookings WHERE status = 'active' AND reminded = 0 AND day <= ? "
            "ORDER BY day, start",
            (until.isoformat(),),
        ).fetchall()
        return [_row_to_booking(row) for row in rows]

    # ---------- зміни ----------

    def add(
        self,
        *,
        user_id: int,
        user_name: str,
        username: str | None,
        service_key: str,
        service_name: str,
        day: date,
        start: str,
        duration: int,
        created_at: datetime,
    ) -> Booking:
        """Створює запис. Перевірка перетину й вставка — в одній транзакції."""
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            for busy_start, busy_duration in self.booked_on(day):
                if overlaps(to_minutes(start), duration, to_minutes(busy_start), busy_duration):
                    raise SlotTaken()
            cursor = self.conn.execute(
                "INSERT INTO bookings (user_id, user_name, username, service_key, service_name, "
                "day, start, duration, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    user_name,
                    username,
                    service_key,
                    service_name,
                    day.isoformat(),
                    start,
                    duration,
                    created_at.isoformat(timespec="minutes"),
                ),
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        booking = self.get(cursor.lastrowid)
        assert booking is not None
        return booking

    def cancel(self, booking_id: int) -> bool:
        cursor = self.conn.execute(
            "UPDATE bookings SET status = 'cancelled' WHERE id = ? AND status = 'active'",
            (booking_id,),
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def mark_reminded(self, booking_id: int) -> None:
        self.conn.execute("UPDATE bookings SET reminded = 1 WHERE id = ?", (booking_id,))
        self.conn.commit()
