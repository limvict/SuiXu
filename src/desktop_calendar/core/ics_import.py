# coding: utf-8
"""本地 iCalendar 文件解析；只导入不重复的单次日程。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class ICSEvent:
    title: str
    date: str
    time: str = ""
    duration_minutes: int = 60
    note: str = ""


@dataclass(frozen=True)
class ICSPreview:
    events: tuple[ICSEvent, ...]
    skipped: tuple[str, ...]


def _unfold_lines(content: str) -> list[str]:
    result: list[str] = []
    for line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and result:
            result[-1] += line[1:]
        else:
            result.append(line)
    return result


def _property(line: str) -> tuple[str, dict[str, str], str] | None:
    if ":" not in line:
        return None
    left, value = line.split(":", 1)
    parts = left.split(";")
    params = {}
    for part in parts[1:]:
        if "=" in part:
            key, param_value = part.split("=", 1)
            params[key.upper()] = param_value.strip('"')
    return parts[0].upper(), params, value


def _parse_datetime(params: dict[str, str], value: str) -> date | datetime:
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value, "%Y%m%d").date()
    utc = value.endswith("Z")
    raw = value[:-1] if utc else value
    parsed = datetime.strptime(raw, "%Y%m%dT%H%M%S" if len(raw) == 15 else "%Y%m%dT%H%M")
    if utc:
        return parsed.replace(tzinfo=ZoneInfo("UTC")).astimezone().replace(tzinfo=None)
    tzid = params.get("TZID")
    if tzid:
        try:
            parsed = parsed.replace(tzinfo=ZoneInfo(tzid))
        except ZoneInfoNotFoundError as error:
            raise ValueError(f"不支持时区 {tzid}") from error
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _unescape(value: str) -> str:
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def parse_ics(content: str) -> ICSPreview:
    """解析 VEVENT；重复规则和无法识别的事件会在 skipped 中明确报告。"""
    if not isinstance(content, str) or "BEGIN:VCALENDAR" not in content.upper():
        raise ValueError("文件不是有效的 iCalendar 日历")

    events: list[ICSEvent] = []
    skipped: list[str] = []
    current: dict[str, tuple[dict[str, str], str]] | None = None
    for line in _unfold_lines(content):
        if line.upper() == "BEGIN:VEVENT":
            current = {}
            continue
        if line.upper() == "END:VEVENT":
            if current is None:
                continue
            title = _unescape(current.get("SUMMARY", ({}, "未命名日程"))[1]).strip()
            try:
                if any(key in current for key in ("RRULE", "RDATE")):
                    raise ValueError("重复规则不支持")
                if "DTSTART" not in current:
                    raise ValueError("缺少 DTSTART")
                start = _parse_datetime(*current["DTSTART"])
                end = _parse_datetime(*current["DTEND"]) if "DTEND" in current else None
                if isinstance(start, datetime):
                    event_date = start.date()
                    event_time = start.strftime("%H:%M")
                    duration = 60
                    if isinstance(end, datetime):
                        minutes = int((end - start).total_seconds() // 60)
                        if minutes <= 0:
                            raise ValueError("DTEND 必须晚于 DTSTART")
                        duration = min(max(minutes, 15), 1440)
                    elif isinstance(end, date):
                        raise ValueError("DTSTART 与 DTEND 类型不一致")
                else:
                    event_date = start
                    event_time = ""
                    duration = 60
                    if isinstance(end, date) and end <= start:
                        raise ValueError("全天事件的 DTEND 必须晚于 DTSTART")
                note = _unescape(current.get("DESCRIPTION", ({}, ""))[1]).strip()
                events.append(
                    ICSEvent(
                        title or "未命名日程", event_date.isoformat(), event_time, duration, note
                    )
                )
            except (TypeError, ValueError, OverflowError) as error:
                skipped.append(f"{title or '未命名日程'}：{error}")
            current = None
            continue
        if current is not None:
            parsed = _property(line)
            if parsed is not None:
                name, params, value = parsed
                current[name] = (params, value)

    if current is not None:
        skipped.append("存在未闭合的 VEVENT")
    if not events and not skipped:
        raise ValueError("日历中没有 VEVENT 事件")
    return ICSPreview(tuple(events), tuple(skipped))
