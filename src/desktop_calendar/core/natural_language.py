# coding: utf-8
"""本地中文快速日程解析。"""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

_WEEKDAYS = {
    "一": 0,
    "二": 1,
    "三": 2,
    "四": 3,
    "五": 4,
    "六": 5,
    "日": 6,
    "天": 6,
}


@dataclass(frozen=True)
class ParsedSchedule:
    title: str
    date: date
    time: str = ""
    repeat: str = "none"
    remind_minutes: int = 0


def parse_natural_schedule(text: str, *, base_date: date | None = None) -> ParsedSchedule | None:
    """解析常见中文日期、时间、重复和提前提醒表达，不调用网络或 AI 服务。"""
    if not isinstance(text, str) or not text.strip():
        return None

    reference = base_date or date.today()
    remaining = text.strip()
    target_date = reference
    repeat = "none"

    repeat_match = re.search(
        r"每(天|日|周[一二三四五六日天]?|星期[一二三四五六日天]?|月|年)", remaining
    )
    if repeat_match:
        cadence = repeat_match.group(1)
        if cadence in ("天", "日"):
            repeat = "daily"
        elif cadence.startswith(("周", "星期")):
            repeat = "weekly"
            weekday = cadence[2:] if cadence.startswith("星期") else cadence[1:]
            if weekday:
                delta = (_WEEKDAYS[weekday] - reference.weekday()) % 7
                target_date = reference + timedelta(days=delta)
        elif cadence == "月":
            repeat = "monthly"
        else:
            repeat = "yearly"
        remaining = remaining[: repeat_match.start()] + remaining[repeat_match.end() :]

    relative = re.search(r"大后天|后天|明天|今天|今日", remaining)
    if relative:
        offsets = {"今天": 0, "今日": 0, "明天": 1, "后天": 2, "大后天": 3}
        target_date = reference + timedelta(days=offsets[relative.group()])
        remaining = remaining[: relative.start()] + remaining[relative.end() :]
    else:
        weekday_match = re.search(r"(?:这|本|下)?(?:周|星期)([一二三四五六日天])", remaining)
        if weekday_match:
            prefix = remaining[weekday_match.start() : weekday_match.start() + 1]
            weeks = 1 if prefix == "下" else 0
            delta = (_WEEKDAYS[weekday_match.group(1)] - reference.weekday()) % 7
            target_date = reference + timedelta(days=delta + 7 * weeks)
            remaining = remaining[: weekday_match.start()] + remaining[weekday_match.end() :]
        else:
            date_match = re.search(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]?", remaining)
            if date_match:
                year = int(date_match.group(1) or reference.year)
                try:
                    target_date = date(year, int(date_match.group(2)), int(date_match.group(3)))
                except ValueError:
                    return None
                remaining = remaining[: date_match.start()] + remaining[date_match.end() :]
            else:
                monthly_match = (
                    re.search(r"(\d{1,2})[日号]", remaining) if repeat == "monthly" else None
                )
                if monthly_match:
                    month_day = int(monthly_match.group(1))
                    target_date = reference.replace(
                        day=min(month_day, monthrange(reference.year, reference.month)[1])
                    )
                    if target_date < reference:
                        year = reference.year + (reference.month == 12)
                        month = 1 if reference.month == 12 else reference.month + 1
                        target_date = date(year, month, min(month_day, monthrange(year, month)[1]))
                    remaining = (
                        remaining[: monthly_match.start()] + remaining[monthly_match.end() :]
                    )
                else:
                    iso_match = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", remaining)
                    if iso_match:
                        try:
                            target_date = date(*(int(part) for part in iso_match.groups()))
                        except ValueError:
                            return None
                        remaining = remaining[: iso_match.start()] + remaining[iso_match.end() :]

    time_match = re.search(
        r"(上午|早上|中午|下午|晚上|今晚)?\s*(\d{1,2})(?::(\d{2})|点(?:半|(\d{1,2})分?)?)",
        remaining,
    )
    time_text = ""
    if time_match:
        hour = int(time_match.group(2))
        minute = (
            30
            if time_match.group(3) is None and time_match.group(0).endswith("半")
            else int(time_match.group(3) or time_match.group(4) or 0)
        )
        period = time_match.group(1) or ""
        if minute > 59 or hour > 24 or (hour == 24 and minute):
            return None
        if period in ("下午", "晚上", "今晚") and hour < 12:
            hour += 12
        elif period in ("上午", "早上") and hour == 12:
            hour = 0
        elif period == "中午" and hour < 11:
            hour += 12
        if hour > 23:
            return None
        time_text = f"{hour:02d}:{minute:02d}"
        remaining = remaining[: time_match.start()] + remaining[time_match.end() :]
    elif re.search(r"(上午|早上|中午|下午|晚上|今晚)?\s*\d{1,2}(?::\d{2}|点)", remaining):
        return None

    reminder_match = re.search(r"(?:提前|前)\s*(\d+)\s*(分钟|分|小时|时)(?:提醒)?", remaining)
    remind_minutes = 0
    if reminder_match:
        value = int(reminder_match.group(1))
        remind_minutes = value * 60 if reminder_match.group(2) in ("小时", "时") else value
        if remind_minutes > 1440:
            return None
        remaining = remaining[: reminder_match.start()] + remaining[reminder_match.end() :]

    if remind_minutes and not time_text:
        return None
    title = re.sub(r"\s+", " ", remaining).strip(" ，,、;；-")
    if title.startswith("提醒我"):
        title = title[3:].strip()
    if title.startswith("安排"):
        title = title[2:].strip()
    if not title:
        return None
    return ParsedSchedule(title, target_date, time_text, repeat, remind_minutes)
