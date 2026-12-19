import json
from datetime import datetime

import pytest

from config import load_settings
from db import Database
from service import BookingService

SETTINGS = {
    "business_name": "Тест",
    "timezone": "Europe/Kyiv",
    "work_start": "10:00",
    "work_end": "18:00",
    "slot_step_minutes": 30,
    "days_ahead": 7,
    "min_notice_minutes": 60,
    "reminder_hours": 24,
    "max_active_per_user": 2,
    "days_off": [6],
    "breaks": [["13:00", "14:00"]],
    "services": [
        {"key": "cut", "name": "Стрижка", "duration_minutes": 60},
        {"key": "beard", "name": "Борода", "duration_minutes": 30},
    ],
}

# Понеділок, 21 грудня 2026, 09:00
NOW = datetime(2026, 12, 21, 9, 0)


@pytest.fixture
def settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(SETTINGS, ensure_ascii=False), encoding="utf-8")
    return load_settings(path, token="t", admin_id=1)


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def svc(settings, db):
    return BookingService(settings, db)


def book(svc, user_id=10, service="cut", day=None, start="10:00", now=NOW):
    return svc.book(
        user_id=user_id,
        user_name=f"User {user_id}",
        username=None,
        service_key=service,
        day=day or NOW.date(),
        start=start,
        now=now,
    )
