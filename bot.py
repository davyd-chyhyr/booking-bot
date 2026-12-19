"""Обробники Telegram: діалог запису, «Мої записи», команди майстра, нагадування."""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, Message, User

import keyboards as kb
from config import Settings
from dates import format_day, format_day_long, parse_day, parse_month
from db import Booking
from export import schedule_to_xlsx
from service import BookingError, BookingService

log = logging.getLogger(__name__)


def user_label(user: User) -> str:
    return user.full_name or str(user.id)


def booking_text(booking: Booking) -> str:
    return (
        f"<b>{escape(booking.service_name)}</b>\n"
        f"📅 {format_day_long(booking.day)}, {booking.start} ({booking.duration} хв)"
    )


def admin_booking_line(booking: Booking) -> str:
    who = escape(booking.user_name)
    if booking.username:
        who += f" (@{escape(booking.username)})"
    return f"{booking.start} · {escape(booking.service_name)} · {who}"


async def safe_edit(call: CallbackQuery, text: str, reply_markup=None) -> None:
    """Змінює повідомлення з кнопками. Якщо воно недоступне (дуже старе) — надсилає нове."""
    message = call.message
    if isinstance(message, Message):
        try:
            await message.edit_text(text, reply_markup=reply_markup)
        except TelegramBadRequest as error:
            if "message is not modified" not in str(error):
                raise
        return
    chat_id = message.chat.id if message is not None else call.from_user.id
    await call.bot.send_message(chat_id, text, reply_markup=reply_markup)


async def notify_admin(bot: Bot, settings: Settings, text: str) -> None:
    try:
        await bot.send_message(settings.admin_id, text)
    except TelegramAPIError as error:
        # Майстер міг ще не написати боту /start — запис від цього не має ламатися.
        log.warning("Не вдалося сповістити майстра: %s", error)


def build_router(svc: BookingService, settings: Settings) -> Router:
    router = Router()

    def is_admin(user_id: int) -> bool:
        return user_id == settings.admin_id

    # ---------- клієнт ----------

    @router.message(CommandStart())
    async def start(message: Message) -> None:
        extra = ""
        if is_admin(message.from_user.id):
            extra = (
                "\n\n<b>Ви майстер.</b> Команди:\n"
                "/schedule [сьогодні | завтра | ДД.ММ] — розклад на день\n"
                "/export [РРРР-ММ] — розклад місяця в Excel"
            )
        await message.answer(
            f"Вітаю! Це запис онлайн: <b>{escape(settings.business_name)}</b>.\n"
            f"Працюємо {settings.work_start}–{settings.work_end}."
            f"{extra}",
            reply_markup=kb.main_menu(),
        )

    @router.message(Command("book"))
    @router.message(F.text == kb.BTN_BOOK)
    async def book(message: Message) -> None:
        await message.answer("Оберіть послугу:", reply_markup=kb.services_kb(settings))

    @router.callback_query(F.data.startswith("s:"))
    async def choose_service(call: CallbackQuery) -> None:
        key = call.data.split(":", 1)[1]
        service = settings.service(key)
        if service is None:
            await call.answer("Такої послуги немає", show_alert=True)
            return
        days = svc.days(key, settings.now())
        if not days:
            await call.answer("На найближчий час вільних місць немає", show_alert=True)
            return
        await safe_edit(
            call,
            f"<b>{escape(service.name)}</b> ({service.duration_minutes} хв)\nОберіть день:",
            kb.days_kb(key, days),
        )
        await call.answer()

    @router.callback_query(F.data == "back:s")
    async def back_to_services(call: CallbackQuery) -> None:
        await safe_edit(call, "Оберіть послугу:", kb.services_kb(settings))
        await call.answer()

    @router.callback_query(F.data.startswith("back:d:"))
    async def back_to_days(call: CallbackQuery) -> None:
        key = call.data.split(":", 2)[2]
        service = settings.service(key)
        if service is None:
            await call.answer()
            return
        days = svc.days(key, settings.now())
        await safe_edit(
            call,
            f"<b>{escape(service.name)}</b> ({service.duration_minutes} хв)\nОберіть день:",
            kb.days_kb(key, days),
        )
        await call.answer()

    @router.callback_query(F.data.startswith("d:"))
    async def choose_day(call: CallbackQuery) -> None:
        try:
            _, key, raw_day = call.data.split(":")
            day = date.fromisoformat(raw_day)
        except ValueError:
            await call.answer()
            return
        service = settings.service(key)
        if service is None:
            await call.answer()
            return
        times = svc.times(key, day, settings.now())
        if not times:
            await call.answer("На цей день місць більше немає", show_alert=True)
            days = svc.days(key, settings.now())
            await safe_edit(call, "Оберіть день:", kb.days_kb(key, days))
            return
        await safe_edit(
            call,
            f"<b>{escape(service.name)}</b>, {format_day_long(day)}\nОберіть час:",
            kb.times_kb(key, day, times),
        )
        await call.answer()

    @router.callback_query(F.data.startswith("t:"))
    async def choose_time(call: CallbackQuery, bot: Bot) -> None:
        try:
            _, key, raw_day, code = call.data.split(":")
            day = date.fromisoformat(raw_day)
        except ValueError:
            await call.answer()
            return
        start = kb.parse_time_code(code)
        if start is None:
            await call.answer()
            return
        user = call.from_user
        try:
            booking = svc.book(
                user_id=user.id,
                user_name=user_label(user),
                username=user.username,
                service_key=key,
                day=day,
                start=start,
                now=settings.now(),
            )
        except BookingError as error:
            await call.answer(str(error), show_alert=True)
            # Показуємо актуальні часи, щоб не залишати застарілі кнопки.
            times = svc.times(key, day, settings.now())
            if times:
                await safe_edit(call, "Оберіть інший час:", kb.times_kb(key, day, times))
            else:
                await safe_edit(call, "Оберіть день:", kb.days_kb(key, svc.days(key, settings.now())))
            return
        await safe_edit(
            call,
            f"✅ Ви записані!\n\n{booking_text(booking)}\n\n"
            f"Нагадаємо за {settings.reminder_hours} год. Скасувати запис можна в «Мої записи».",
        )
        await call.answer()
        await notify_admin(
            bot,
            settings,
            f"🆕 Новий запис\n{format_day_long(booking.day)}\n{admin_booking_line(booking)}",
        )

    @router.message(Command("my"))
    @router.message(F.text == kb.BTN_MY)
    async def my_bookings(message: Message) -> None:
        bookings = svc.db.active_for_user(message.from_user.id, settings.now().date())
        # Минулі сьогоднішні записи не показуємо.
        now = settings.now()
        bookings = [b for b in bookings if b.starts_at > now]
        if not bookings:
            await message.answer("Активних записів немає. Натисніть «Записатися».")
            return
        lines = [f"{format_day_long(b.day)}, {b.start} — {escape(b.service_name)}" for b in bookings]
        await message.answer("Ваші записи:\n\n" + "\n".join(lines), reply_markup=kb.cancel_kb(bookings))

    @router.callback_query(F.data.startswith("c:"))
    async def cancel_booking(call: CallbackQuery, bot: Bot) -> None:
        try:
            booking_id = int(call.data.split(":", 1)[1])
        except ValueError:
            await call.answer()
            return
        try:
            booking = svc.cancel(
                booking_id, call.from_user.id, settings.now(), is_admin=is_admin(call.from_user.id)
            )
        except BookingError as error:
            await call.answer(str(error), show_alert=True)
            return
        await safe_edit(call, f"Запис скасовано.\n\n{booking_text(booking)}")
        await call.answer()
        if booking.user_id != settings.admin_id:
            await notify_admin(
                bot,
                settings,
                f"❌ Скасовано запис\n{format_day_long(booking.day)}\n{admin_booking_line(booking)}",
            )

    # ---------- майстер ----------

    @router.message(Command("schedule"))
    async def schedule(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        day = parse_day(command.args, settings.now().date())
        if day is None:
            await message.answer("Не зрозумів дату. Приклади: /schedule завтра, /schedule 25.12")
            return
        bookings = svc.db.schedule(day, day)
        if not bookings:
            await message.answer(f"{format_day_long(day)}: записів немає.")
            return
        lines = [admin_booking_line(b) for b in bookings]
        await message.answer(f"<b>{format_day_long(day)}</b>\n\n" + "\n".join(lines))

    @router.message(Command("export"))
    async def export(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        period = parse_month(command.args, settings.now().date())
        if period is None:
            await message.answer("Формат: /export 2026-12 (рік-місяць) або просто /export.")
            return
        first, last = period
        bookings = svc.db.schedule(first, last, include_cancelled=True)
        if not bookings:
            await message.answer("За цей місяць записів немає.")
            return
        data = schedule_to_xlsx(bookings, title=f"{first:%Y-%m}")
        await message.answer_document(
            BufferedInputFile(data, filename=f"schedule_{first:%Y-%m}.xlsx"),
            caption=f"Розклад {first:%m.%Y}: {sum(b.status == 'active' for b in bookings)} активних",
        )

    return router


async def reminder_loop(bot: Bot, svc: BookingService, settings: Settings, interval: int = 60) -> None:
    """Раз на хвилину шукає записи, про які час нагадати, і надсилає повідомлення."""
    while True:
        try:
            for booking in svc.due_reminders(settings.now()):
                try:
                    await bot.send_message(
                        booking.user_id,
                        f"⏰ Нагадування про запис\n\n{booking_text(booking)}\n\n"
                        "Скасувати: «Мої записи».",
                    )
                except TelegramAPIError as error:
                    log.warning("Нагадування для %s не надіслано: %s", booking.user_id, error)
                # Позначаємо в будь-якому разі, щоб не повторювати спроби щохвилини.
                svc.db.mark_reminded(booking.id)
        except Exception:  # цикл не має помирати від разової помилки
            log.exception("Помилка в циклі нагадувань")
        await asyncio.sleep(interval)
