"""Locale-independent date and time formats shared by storage and UI."""

from __future__ import annotations

from datetime import date, datetime, time

DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"
DATETIME_FORMAT = f"{DATE_FORMAT} {TIME_FORMAT}"

QT_DATE_FORMAT = "yyyy-MM-dd"
QT_TIME_FORMAT = "HH:mm"


def format_date(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}-{value.day:02d}"


def format_time(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def format_datetime(value: datetime) -> str:
    return f"{format_date(value.date())} {format_time(value.time())}"
