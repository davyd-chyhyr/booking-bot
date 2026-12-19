"""Експорт розкладу в Excel (для майстра)."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from db import Booking
from dates import WEEKDAYS

HEADERS = ["Дата", "День", "Час", "Послуга", "Хвилин", "Клієнт", "Telegram", "Статус"]
WIDTHS = [20, 6, 8, 22, 9, 24, 20, 12]  # перша колонка вміщує й підписи підсумків
STATUS_TEXT = {"active": "активний", "cancelled": "скасований"}


def schedule_to_xlsx(bookings: list[Booking], title: str = "Розклад") -> bytes:
    """Повертає .xlsx як байти: рядок на запис, активні й скасовані різним кольором."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]

    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2F5597")
        cell.alignment = Alignment(horizontal="center")

    for booking in bookings:
        ws.append(
            [
                booking.day,
                WEEKDAYS[booking.day.weekday()],
                booking.start,
                booking.service_name,
                booking.duration,
                booking.user_name,
                f"@{booking.username}" if booking.username else "",
                STATUS_TEXT.get(booking.status, booking.status),
            ]
        )
        row = ws.max_row
        ws.cell(row=row, column=1).number_format = "DD.MM.YYYY"
        if booking.status == "cancelled":
            for cell in ws[row]:
                cell.font = Font(color="999999", strike=True)

    for index, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=index).column_letter].width = width
    ws.freeze_panes = "A2"

    active = [b for b in bookings if b.status == "active"]
    ws.append([])
    ws.append(["Активних записів", len(active)])
    ws.append(["Годин роботи", round(sum(b.duration for b in active) / 60, 1)])
    for row in (ws.max_row - 1, ws.max_row):
        ws.cell(row=row, column=1).font = Font(bold=True)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
