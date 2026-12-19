"""Наскрізний тест діалогу: справжні обробники aiogram, але без мережі.

Виклики до Telegram API перехоплюються й записуються в список.
"""

import asyncio

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Update

from bot import build_router

USER = {"id": 42, "is_bot": False, "first_name": "Іра", "username": "ira"}
ADMIN = {"id": 1, "is_bot": False, "first_name": "Майстер"}
BOT_USER = {"id": 9, "is_bot": True, "first_name": "bot"}


class Chat:
    def __init__(self, svc, settings, monkeypatch):
        self.calls = []

        async def fake_call(bot, method, request_timeout=None):
            self.calls.append((type(method).__name__, method.model_dump(exclude_none=True)))
            return True

        monkeypatch.setattr(Bot, "__call__", fake_call)
        self.bot = Bot("123:TEST")
        self.dp = Dispatcher()
        self.dp.include_router(build_router(svc, settings))
        self.update_id = 0

    def _update(self, **fields):
        self.update_id += 1
        return Update.model_validate({"update_id": self.update_id, **fields})

    def send(self, text, user=USER):
        entities = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else None
        chat = {"id": user["id"], "type": "private"}
        message = {"message_id": self.update_id + 1, "date": 1700000000, "chat": chat, "from": user, "text": text}
        if entities:
            message["entities"] = entities
        return asyncio.run(self.dp.feed_update(self.bot, self._update(message=message)))

    def tap(self, data, user=USER):
        chat = {"id": user["id"], "type": "private"}
        callback = {
            "id": str(self.update_id + 1),
            "from": user,
            "chat_instance": "x",
            "data": data,
            "message": {"message_id": 5, "date": 1700000000, "chat": chat, "from": BOT_USER, "text": "x"},
        }
        return asyncio.run(self.dp.feed_update(self.bot, self._update(callback_query=callback)))

    def texts(self, to=None):
        return [
            c[1].get("text", "")
            for c in self.calls
            if c[0] in ("SendMessage", "EditMessageText") and (to is None or c[1].get("chat_id") == to)
        ]


@pytest.fixture
def chat(svc, settings, monkeypatch):
    return Chat(svc, settings, monkeypatch)


def test_full_booking_and_cancel_flow(chat, svc, settings):
    now = settings.now()
    chat.send("/start")
    chat.send("📅 Записатися")
    chat.tap("s:cut")
    day = svc.days("cut", now)[0]
    chat.tap(f"d:cut:{day.isoformat()}")
    start = svc.times("cut", day, now)[0]
    chat.tap(f"t:cut:{day.isoformat()}:{start.replace(':', '')}")

    bookings = svc.db.active_for_user(42, now.date())
    assert len(bookings) == 1 and bookings[0].start == start
    assert any("Ви записані" in text for text in chat.texts(42))
    assert any("Новий запис" in text for text in chat.texts(1))  # майстер отримав сповіщення

    chat.send("📋 Мої записи")
    assert any("Ваші записи" in text for text in chat.texts(42))

    chat.tap(f"c:{bookings[0].id}")
    assert svc.db.active_for_user(42, now.date()) == []
    assert any("Скасовано запис" in text for text in chat.texts(1))


def test_taken_slot_is_rejected_for_second_user(chat, svc, settings):
    now = settings.now()
    day = svc.days("cut", now)[0]
    start = svc.times("cut", day, now)[0]
    data = f"t:cut:{day.isoformat()}:{start.replace(':', '')}"
    chat.tap(data)
    other = {"id": 77, "is_bot": False, "first_name": "Олег"}
    chat.tap(data, user=other)
    assert svc.db.active_for_user(77, now.date()) == []
    alerts = [c[1] for c in chat.calls if c[0] == "AnswerCallbackQuery" and c[1].get("show_alert")]
    assert alerts  # другий клієнт побачив повідомлення про зайнятий час


def test_admin_commands_are_hidden_from_clients(chat):
    chat.send("/schedule")
    chat.send("/export")
    assert chat.calls == []  # клієнт не отримує жодної відповіді

    chat.send("/schedule", user=ADMIN)
    assert any("записів немає" in text for text in chat.texts(1))


def test_garbage_callback_data_does_not_crash(chat):
    for data in ["s:nope", "d:cut:not-a-date", "t:cut:2026-12-21:99zz", "c:abc", "d:cut"]:
        chat.tap(data)
