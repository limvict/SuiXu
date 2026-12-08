from datetime import date, datetime, time

from desktop_calendar.utils.datetime_format import (
    DATE_FORMAT,
    DATETIME_FORMAT,
    QT_DATE_FORMAT,
    QT_TIME_FORMAT,
    TIME_FORMAT,
    format_date,
    format_datetime,
    format_time,
)


def test_formatters_use_fixed_iso_date_and_24_hour_time():
    assert DATE_FORMAT == "%Y-%m-%d"
    assert TIME_FORMAT == "%H:%M"
    assert DATETIME_FORMAT == "%Y-%m-%d %H:%M"
    assert QT_DATE_FORMAT == "yyyy-MM-dd"
    assert QT_TIME_FORMAT == "HH:mm"
    assert format_date(date(2026, 12, 7)) == "2026-12-07"
    assert format_time(time(8, 5, 59)) == "08:05"
    assert format_datetime(datetime(2026, 12, 7, 20, 5, 59)) == "2026-12-07 20:05"
