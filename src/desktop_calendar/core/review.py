# coding: utf-8
"""月度 / 年度回顾：把专注、考勤、心情、日程与重要日子聚合成一页。"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, timedelta

from .important_days import get_next_important_day_date, normalize_important_day
from .mood import MOOD_CHOICES


@dataclass
class ReviewData:
    title: str
    focus_count: int
    focus_minutes: int
    focus_buckets: list[tuple[str, int]]
    attendance_days: int
    attendance_minutes: int
    attendance_workdays: int
    attendance_overtime: int
    attendance_late: int
    attendance_early: int
    mood_counts: dict[str, int] = field(default_factory=dict)
    schedule_total: int = 0
    schedule_done: int = 0
    important_items: list[tuple[str, date]] = field(default_factory=list)
    insights: list[str] = field(default_factory=list)

    @property
    def mood_total(self) -> int:
        return sum(self.mood_counts.values())


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def _focus_buckets(records, start: date, end: date, *, yearly: bool) -> list[tuple[str, int]]:
    if yearly:
        buckets = [(f"{month}月", 0) for month in range(1, 13)]
        for record in records:
            day = date.fromisoformat(record.date)
            if start <= day <= end:
                label, minutes = buckets[day.month - 1]
                buckets[day.month - 1] = (label, minutes + record.minutes)
        return buckets
    buckets: list[tuple[str, int]] = []
    cursor = start
    while cursor <= end:
        chunk_end = min(end, cursor + timedelta(days=6))
        buckets.append((f"{cursor.day}-{chunk_end.day}", 0))
        cursor = chunk_end + timedelta(days=1)
    for record in records:
        day = date.fromisoformat(record.date)
        if not (start <= day <= end):
            continue
        index = min(len(buckets) - 1, (day - start).days // 7)
        label, minutes = buckets[index]
        buckets[index] = (label, minutes + record.minutes)
    return buckets


def _attendance_totals(
    attendance_store, start: date, end: date
) -> tuple[int, int, int, int, int, int]:
    days = minutes = workdays = overtime = late = early = 0
    as_of = min(end, date.today())
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        summary = attendance_store.month_summary(year, month, as_of=as_of)
        days += summary.attended_days
        minutes += summary.total_minutes
        workdays += summary.workdays
        overtime += summary.total_overtime
        late += summary.late_count
        early += summary.early_count
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return days, minutes, workdays, overtime, late, early


def _schedule_totals(schedule_manager, start: date, end: date) -> tuple[int, int]:
    if hasattr(schedule_manager, "occurrences_between"):
        occurrences = schedule_manager.occurrences_between(start, end)
        return len(occurrences), sum(
            1
            for _day, item in occurrences
            if item.repeat == "none" and "@" not in item.id and item.done
        )
    total = done = 0
    day = start
    while day <= end:
        schedules = schedule_manager.on(day)
        total += len(schedules)
        done += sum(1 for item in schedules if item.repeat == "none" and item.done)
        day += timedelta(days=1)
    return total, done


def _actionable_insights(
    *,
    focus_log,
    schedule_manager,
    start: date,
    end: date,
    previous_start: date,
    previous_end: date,
) -> list[str]:
    records = focus_log.records_between(start, end)
    previous_records = focus_log.records_between(previous_start, previous_end)
    focus_minutes = sum(item.minutes for item in records)
    previous_minutes = sum(item.minutes for item in previous_records)
    if previous_minutes:
        delta = focus_minutes - previous_minutes
        if delta:
            direction = "增加" if delta > 0 else "减少"
            insights = [f"专注时长较上一周期{direction} {abs(delta)} 分钟。"]
        else:
            insights = ["专注时长与上一周期持平。"]
    else:
        insights = (
            ["本周期已有专注记录，可继续保持节奏。"]
            if focus_minutes
            else ["本周期还没有专注记录，可以从一次短时专注开始。"]
        )

    weekdays: dict[int, int] = {}
    for record in records:
        weekdays[date.fromisoformat(record.date).weekday()] = (
            weekdays.get(date.fromisoformat(record.date).weekday(), 0) + record.minutes
        )
    if weekdays:
        weekday = max(weekdays, key=weekdays.get)
        insights.append(
            f"本周期专注最集中的日子是周{'一二三四五六日'[weekday]}，共 {weekdays[weekday]} 分钟。"
        )

    if hasattr(schedule_manager, "occurrences_between"):
        occurrences = schedule_manager.occurrences_between(start, end)
        one_off = [
            (day, item) for day, item in occurrences if item.repeat == "none" and "@" not in item.id
        ]
        done = sum(item.done for _, item in one_off)
        if one_off:
            rate = round(done * 100 / len(one_off))
            insights.append(f"一次性日程完成率为 {rate}%（{done}/{len(one_off)}）。")
            open_days: dict[int, int] = {}
            for day, item in one_off:
                if not item.done:
                    open_days[day.weekday()] = open_days.get(day.weekday(), 0) + 1
            if open_days:
                weekday = max(open_days, key=open_days.get)
                insights.append(
                    f"未完成日程较多集中在周{'一二三四五六日'[weekday]}，可考虑重新安排该日负荷。"
                )
    return insights


def _important_items(items, start: date, end: date) -> list[tuple[str, date]]:
    result = []
    for raw in items or []:
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        try:
            normalized = normalize_important_day(raw)
            next_date = get_next_important_day_date(normalized, start, include_base=True)
        except (TypeError, ValueError):
            continue
        if next_date is not None and start <= next_date <= end:
            result.append((raw["name"], next_date))
    return sorted(result, key=lambda item: item[1])


def month_review(
    year: int,
    month: int,
    *,
    focus_log,
    mood_store,
    attendance_store,
    schedule_manager,
    important_days,
) -> ReviewData:
    start, end = _month_bounds(year, month)
    records = focus_log.records_between(start, end)
    moods = {
        day: record
        for day, record in mood_store.all().items()
        if isinstance(day, str) and start.isoformat() <= day <= end.isoformat()
    }
    mood_counts = dict.fromkeys(MOOD_CHOICES, 0)
    for record in moods.values():
        mood = record.get("mood")
        if mood in mood_counts:
            mood_counts[mood] += 1
    (
        attendance_days,
        attendance_minutes,
        workdays,
        overtime,
        late,
        early,
    ) = _attendance_totals(attendance_store, start, end)
    schedule_total, schedule_done = _schedule_totals(schedule_manager, start, end)
    previous_year, previous_month = (year - 1, 12) if month == 1 else (year, month - 1)
    previous_start, previous_end = _month_bounds(previous_year, previous_month)
    return ReviewData(
        title=f"{year}年{month:02d}月",
        focus_count=len(records),
        focus_minutes=sum(record.minutes for record in records),
        focus_buckets=_focus_buckets(records, start, end, yearly=False),
        attendance_days=attendance_days,
        attendance_minutes=attendance_minutes,
        attendance_workdays=workdays,
        attendance_overtime=overtime,
        attendance_late=late,
        attendance_early=early,
        mood_counts=mood_counts,
        schedule_total=schedule_total,
        schedule_done=schedule_done,
        important_items=_important_items(important_days, start, end),
        insights=_actionable_insights(
            focus_log=focus_log,
            schedule_manager=schedule_manager,
            start=start,
            end=end,
            previous_start=previous_start,
            previous_end=previous_end,
        ),
    )


def year_review(
    year: int,
    *,
    focus_log,
    mood_store,
    attendance_store,
    schedule_manager,
    important_days,
) -> ReviewData:
    start, end = date(year, 1, 1), date(year, 12, 31)
    records = focus_log.records_between(start, end)
    moods = {
        day: record
        for day, record in mood_store.all().items()
        if isinstance(day, str) and start.isoformat() <= day <= end.isoformat()
    }
    mood_counts = dict.fromkeys(MOOD_CHOICES, 0)
    for record in moods.values():
        mood = record.get("mood")
        if mood in mood_counts:
            mood_counts[mood] += 1
    (
        attendance_days,
        attendance_minutes,
        workdays,
        overtime,
        late,
        early,
    ) = _attendance_totals(attendance_store, start, end)
    schedule_total, schedule_done = _schedule_totals(schedule_manager, start, end)
    previous_start, previous_end = date(year - 1, 1, 1), date(year - 1, 12, 31)
    return ReviewData(
        title=f"{year}年",
        focus_count=len(records),
        focus_minutes=sum(record.minutes for record in records),
        focus_buckets=_focus_buckets(records, start, end, yearly=True),
        attendance_days=attendance_days,
        attendance_minutes=attendance_minutes,
        attendance_workdays=workdays,
        attendance_overtime=overtime,
        attendance_late=late,
        attendance_early=early,
        mood_counts=mood_counts,
        schedule_total=schedule_total,
        schedule_done=schedule_done,
        important_items=_important_items(important_days, start, end),
        insights=_actionable_insights(
            focus_log=focus_log,
            schedule_manager=schedule_manager,
            start=start,
            end=end,
            previous_start=previous_start,
            previous_end=previous_end,
        ),
    )
