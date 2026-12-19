from datetime import date, datetime

from slots import free_slots, overlaps, to_hhmm, to_minutes

MON = date(2026, 12, 21)  # понеділок
SUN = date(2026, 12, 27)  # неділя

KW = dict(work_start="10:00", work_end="14:00", step=30)


def test_time_conversion_roundtrip():
    assert to_minutes("10:30") == 630
    assert to_hhmm(630) == "10:30"
    assert to_hhmm(to_minutes("09:05")) == "09:05"


def test_overlaps_touching_intervals_do_not_overlap():
    assert not overlaps(600, 60, 660, 30)  # 10:00-11:00 і 11:00-11:30
    assert overlaps(600, 60, 630, 30)


def test_all_slots_of_empty_day_respect_duration():
    result = free_slots(MON, 60, [], **KW)
    assert result == ["10:00", "10:30", "11:00", "11:30", "12:00", "12:30", "13:00"]
    assert "13:30" not in result  # 13:30 + 60 хв виходить за кінець роботи


def test_booked_slot_blocks_overlapping_starts():
    result = free_slots(MON, 60, [("11:00", 60)], **KW)
    assert "10:30" not in result  # 10:30-11:30 перетинається
    assert "11:00" not in result and "11:30" not in result
    assert "10:00" in result and "12:00" in result


def test_break_is_not_offered():
    result = free_slots(MON, 30, [], breaks=[("12:00", "13:00")], **KW)
    assert "12:00" not in result and "12:30" not in result
    assert "11:30" in result and "13:00" in result


def test_day_off_has_no_slots():
    assert free_slots(SUN, 30, [], days_off=[6], **KW) == []


def test_past_and_too_soon_slots_hidden_today():
    now = datetime(2026, 12, 21, 10, 15)
    result = free_slots(MON, 30, [], now=now, min_notice=60, **KW)
    assert result[0] == "11:30"  # 10:15 + 60 хв = 11:15 -> перший крок 11:30


def test_past_day_has_no_slots():
    now = datetime(2026, 12, 22, 9, 0)
    assert free_slots(MON, 30, [], now=now, **KW) == []


def test_future_day_ignores_now_time():
    now = datetime(2026, 12, 20, 23, 0)
    assert free_slots(MON, 30, [], now=now, min_notice=60, **KW)[0] == "10:00"
