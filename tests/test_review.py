# coding: utf-8
"""月/年回顾聚合：专注、考勤、心情、日程与重要日子。"""

from datetime import date
from types import SimpleNamespace

from desktop_calendar.config.constants import DEFAULT_THEME
from desktop_calendar.core.review import month_review, year_review
from desktop_calendar.ui.dialogs.review import ReviewDialog
from desktop_calendar.ui.theme.bundle import build_bundle


class _Focus:
    def records_between(self, start, end):
        return [
            SimpleNamespace(date="2024-06-03", minutes=25),
            SimpleNamespace(date="2024-06-05", minutes=50),
            SimpleNamespace(date="2024-06-12", minutes=25),
        ]


class _Mood:
    def all(self):
        return {
            "2024-06-03": {"mood": "good", "note": ""},
            "2024-06-05": {"mood": "great", "note": ""},
            "2024-06-12": {"mood": "good", "note": ""},
        }


class _Attendance:
    def month_summary(self, year, month, as_of=None):
        return SimpleNamespace(
            attended_days=10,
            total_minutes=4800,
            workdays=20,
            total_overtime=60,
            late_count=1,
            early_count=2,
        )


class _Schedules:
    def on(self, day):
        if day.isoformat() == "2024-06-03":
            return [SimpleNamespace(repeat="none", done=True)]
        if day.isoformat() == "2024-06-04":
            return [SimpleNamespace(repeat="none", done=False)]
        return []


def test_month_review_aggregates_all_sources():
    data = month_review(
        2024,
        6,
        focus_log=_Focus(),
        mood_store=_Mood(),
        attendance_store=_Attendance(),
        schedule_manager=_Schedules(),
        important_days=[
            {
                "name": "纪念日",
                "type": "solar",
                "repeat_type": "year",
                "month": 6,
                "day": 10,
            }
        ],
    )
    assert data.title == "2024年06月"
    assert data.focus_count == 3
    assert data.focus_minutes == 100
    assert sum(value for _, value in data.focus_buckets) == 100
    assert data.attendance_days == 10
    assert data.attendance_minutes == 4800
    assert data.mood_total == 3
    assert data.mood_counts["good"] == 2
    assert data.schedule_total == 2
    assert data.schedule_done == 1
    assert data.important_items[0][0] == "纪念日"


def test_year_review_uses_twelve_month_buckets():
    data = year_review(
        2024,
        focus_log=_Focus(),
        mood_store=_Mood(),
        attendance_store=_Attendance(),
        schedule_manager=_Schedules(),
        important_days=[],
    )
    assert data.title == "2024年"
    assert len(data.focus_buckets) == 12
    assert sum(value for _, value in data.focus_buckets) == 100
    assert data.attendance_days == 120


def test_review_dialog_is_sized_at_80_percent(qapp, qtbot):
    bundle = build_bundle("light", dict(DEFAULT_THEME))
    dialog = ReviewDialog(
        focus_log=_Focus(),
        mood_store=_Mood(),
        attendance_store=_Attendance(),
        schedule_manager=_Schedules(),
        important_days=[],
        bundle=bundle,
        selected_date=date(2024, 6, 10),
    )
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.wait(10)

    assert dialog.size().width() == 480
    assert dialog.size().height() == 480
