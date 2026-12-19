"""Бізнес-логіка запису: поєднує налаштування, слоти й базу. Без Telegram."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from config import Service, Settings
from db import Booking, Database, SlotTaken
from slots import free_slots


class BookingError(Exception):
    """Помилка з готовим текстом для користувача."""


class BookingService:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db

    def _service(self, key: str) -> Service:
        service = self.settings.service(key)
        if service is None:
            raise BookingError("Такої послуги немає.")
        return service

    def times(self, service_key: str, day: date, now: datetime) -> list[str]:
        """Вільні години початку для послуги в цей день."""
        service = self._service(service_key)
        s = self.settings
        return free_slots(
            day,
            service.duration_minutes,
            self.db.booked_on(day),
            s.work_start,
            s.work_end,
            s.slot_step_minutes,
            breaks=s.breaks,
            days_off=s.days_off,
            now=now,
            min_notice=s.min_notice_minutes,
        )

    def days(self, service_key: str, now: datetime) -> list[date]:
        """Дні в межах горизонту запису, де є хоч один вільний час."""
        first = now.date()
        result = []
        for offset in range(self.settings.days_ahead + 1):
            day = first + timedelta(days=offset)
            if self.times(service_key, day, now):
                result.append(day)
        return result

    def book(
        self,
        *,
        user_id: int,
        user_name: str,
        username: str | None,
        service_key: str,
        day: date,
        start: str,
        now: datetime,
    ) -> Booking:
        service = self._service(service_key)
        if day > now.date() + timedelta(days=self.settings.days_ahead):
            raise BookingError("Так далеко наперед записатися не можна.")
        if len(self.db.active_for_user(user_id, now.date())) >= self.settings.max_active_per_user:
            raise BookingError(
                f"У вас уже {self.settings.max_active_per_user} активні записи. "
                "Скасуйте один, щоб створити новий."
            )
        # Перевірка за тими самими правилами, що й меню: час має бути в списку вільних.
        if start not in self.times(service_key, day, now):
            raise BookingError("Цей час уже зайнятий або недоступний. Оберіть інший.")
        try:
            booking = self.db.add(
                user_id=user_id,
                user_name=user_name,
                username=username,
                service_key=service.key,
                service_name=service.name,
                day=day,
                start=start,
                duration=service.duration_minutes,
                created_at=now,
            )
        except SlotTaken:
            raise BookingError("Цей час щойно зайняли. Оберіть інший.") from None
        # Візит уже ближче за вікно нагадування: нагадувати одразу після запису безглуздо.
        if booking.starts_at - now <= timedelta(hours=self.settings.reminder_hours):
            self.db.mark_reminded(booking.id)
        return booking

    def cancel(self, booking_id: int, user_id: int, now: datetime, *, is_admin: bool = False) -> Booking:
        booking = self.db.get(booking_id)
        if booking is None or booking.status != "active":
            raise BookingError("Запис не знайдено або вже скасовано.")
        if booking.user_id != user_id and not is_admin:
            raise BookingError("Це не ваш запис.")
        if booking.starts_at <= now:
            raise BookingError("Цей запис уже минув.")
        self.db.cancel(booking_id)
        return booking

    def due_reminders(self, now: datetime) -> list[Booking]:
        """Записи, про які вже час нагадати (за reminder_hours до початку)."""
        horizon = now + timedelta(hours=self.settings.reminder_hours)
        result = []
        for booking in self.db.pending_reminders(horizon.date()):
            if now < booking.starts_at <= horizon:
                result.append(booking)
        return result
