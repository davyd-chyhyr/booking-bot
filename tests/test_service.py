from datetime import date, datetime, timedelta

import pytest

from service import BookingError
from tests.conftest import NOW, book

TOMORROW = NOW.date() + timedelta(days=1)


def test_booking_removes_slot_from_menu(svc):
    assert "11:00" in svc.times("cut", NOW.date(), NOW)
    book(svc, start="11:00")
    times = svc.times("cut", NOW.date(), NOW)
    assert "11:00" not in times
    assert "10:30" not in times  # 10:30-11:30 перетинається із записом
    assert "10:00" in times  # 10:00-11:00 лише торкається


def test_double_booking_rejected(svc):
    book(svc, user_id=1, start="11:00")
    with pytest.raises(BookingError):
        book(svc, user_id=2, start="11:00")


def test_overlap_between_services_rejected(svc):
    book(svc, user_id=1, service="cut", start="11:00")
    with pytest.raises(BookingError):
        book(svc, user_id=2, service="beard", start="11:30")


def test_cannot_book_in_break_or_day_off_or_past(svc):
    with pytest.raises(BookingError):
        book(svc, start="13:00")  # перерва
    with pytest.raises(BookingError):
        book(svc, day=date(2026, 12, 27), start="11:00")  # неділя
    with pytest.raises(BookingError):
        book(svc, start="09:30")  # поза робочим часом


def test_cannot_book_beyond_horizon(svc):
    far = NOW.date() + timedelta(days=30)
    with pytest.raises(BookingError):
        book(svc, day=far, start="11:00")


def test_limit_of_active_bookings_per_user(svc):
    book(svc, start="10:00")
    book(svc, start="11:00")
    with pytest.raises(BookingError):
        book(svc, start="12:00")


def test_cancel_frees_slot_and_checks_owner(svc):
    booking = book(svc, user_id=5, start="11:00")
    with pytest.raises(BookingError):
        svc.cancel(booking.id, user_id=99, now=NOW)  # чужий запис
    svc.cancel(booking.id, user_id=5, now=NOW)
    assert "11:00" in svc.times("cut", NOW.date(), NOW)
    with pytest.raises(BookingError):
        svc.cancel(booking.id, user_id=5, now=NOW)  # вже скасовано


def test_admin_can_cancel_foreign_booking(svc):
    booking = book(svc, user_id=5, start="11:00")
    svc.cancel(booking.id, user_id=1, now=NOW, is_admin=True)
    assert svc.db.get(booking.id).status == "cancelled"


def test_cannot_cancel_past_booking(svc):
    booking = book(svc, user_id=5, start="11:00")
    with pytest.raises(BookingError):
        svc.cancel(booking.id, user_id=5, now=datetime(2026, 12, 21, 11, 30))


def test_days_skip_day_off(svc):
    days = svc.days("cut", NOW)
    assert date(2026, 12, 27) not in days
    assert NOW.date() in days


def test_reminder_due_inside_window_only_once(svc):
    booking = book(svc, day=date(2026, 12, 23), start="12:00")
    assert svc.due_reminders(NOW) == []  # до візиту ще понад 24 год
    later = datetime(2026, 12, 22, 12, 30)
    assert [b.id for b in svc.due_reminders(later)] == [booking.id]
    svc.db.mark_reminded(booking.id)
    assert svc.due_reminders(later) == []


def test_booking_inside_reminder_window_is_not_reminded(svc):
    book(svc, day=TOMORROW, start="10:00")  # до візиту менше доби від 09:00
    assert svc.due_reminders(NOW) == []


def test_cancelled_booking_never_reminded(svc):
    booking = book(svc, day=date(2026, 12, 23), start="12:00")
    svc.cancel(booking.id, user_id=10, now=NOW)
    assert svc.due_reminders(datetime(2026, 12, 22, 12, 30)) == []
