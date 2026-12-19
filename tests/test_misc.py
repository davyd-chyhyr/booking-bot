import json
from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook

import keyboards as kb
from config import ConfigError, load_settings
from dates import parse_day, parse_month
from export import schedule_to_xlsx
from tests.conftest import NOW, book

TODAY = date(2026, 12, 21)


def test_parse_day_variants():
    assert parse_day(None, TODAY) == TODAY
    assert parse_day("сьогодні", TODAY) == TODAY
    assert parse_day("Завтра", TODAY) == date(2026, 12, 22)
    assert parse_day("25.12", TODAY) == date(2026, 12, 25)
    assert parse_day("25.12.2027", TODAY) == date(2027, 12, 25)
    assert parse_day("2026-12-30", TODAY) == date(2026, 12, 30)
    assert parse_day("31.02", TODAY) is None
    assert parse_day("якось", TODAY) is None


def test_parse_month():
    assert parse_month(None, TODAY) == (date(2026, 12, 1), date(2026, 12, 31))
    assert parse_month("2026-02", TODAY) == (date(2026, 2, 1), date(2026, 2, 28))
    assert parse_month("2026-13", TODAY) is None
    assert parse_month("abc", TODAY) is None


def test_time_code_roundtrip_and_validation():
    assert kb.parse_time_code("1030") == "10:30"
    assert kb.parse_time_code("2560") is None
    assert kb.parse_time_code("10:30") is None


def test_callback_data_fits_telegram_limit(settings, svc):
    day = NOW.date()
    markup = kb.times_kb("beard", day, svc.times("beard", day, NOW))
    for row in markup.inline_keyboard:
        for button in row:
            assert len(button.callback_data.encode()) <= 64


def test_export_contains_rows_and_totals(svc):
    first = book(svc, user_id=1, start="10:00")
    second = book(svc, user_id=2, start="11:00")
    svc.cancel(second.id, user_id=2, now=NOW)
    data = schedule_to_xlsx(svc.db.schedule(NOW.date(), NOW.date(), include_cancelled=True))
    sheet = load_workbook(BytesIO(data)).active
    assert [c.value for c in sheet[1]][:4] == ["Дата", "День", "Час", "Послуга"]
    assert sheet.cell(row=2, column=3).value == first.start
    assert sheet.cell(row=3, column=8).value == "скасований"
    values = [row[0].value for row in sheet.iter_rows()]
    assert "Активних записів" in values


def _write(tmp_path, data):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_config_errors_are_readable(tmp_path):
    base = {"services": [{"key": "a", "name": "A", "duration_minutes": 30}]}
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "missing.json")
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, {**base, "work_start": "20:00", "work_end": "10:00"}))
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, {**base, "timezone": "Mars/Base"}))
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, {"services": []}))
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, {"services": [{"key": "Погано!", "name": "A", "duration_minutes": 30}]}))
    (tmp_path / "bad.json").write_text("{не json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "bad.json")


def test_shipped_settings_json_is_valid():
    settings = load_settings("settings.json")
    assert settings.services
