# coding: utf-8
"""统一提醒中心的聚合与处理行为。"""

from datetime import date, timedelta

from PyQt6.QtCore import QObject

from desktop_calendar.core.schedule import ScheduleManager
from desktop_calendar.ui.dialogs.reminder_center import (
    ReminderCenterDialog,
    ReminderItem,
)
from desktop_calendar.ui.main_window.actions import MainWindowActionsMixin


class _ScheduleReminder:
    def snooze(self, _schedule_id, _minutes):
        return True


class _ReminderHost(QObject, MainWindowActionsMixin):
    def __init__(self):
        super().__init__()
        self._dismissed_reminder_date = date.today()
        self._dismissed_reminder_keys = set()
        self._pending_reminder_items = {}
        self.acknowledged = []
        self.reminder_mgr = self

    def acknowledge_reminder(self, token):
        self.acknowledged.append(token)


def test_reminder_center_can_snooze_important_days_and_open_without_dismissing(qapp, tmp_path):
    today = date.today()
    manager = ScheduleManager(tmp_path / "schedules.json")
    pending = [
        ReminderItem(
            "important:today",
            "important_day",
            "今日重要日子",
            "纪念日",
            date_text=today.isoformat(),
            ack_token=today.isoformat(),
        )
    ]
    actions = []
    dialog = ReminderCenterDialog(
        manager,
        _ScheduleReminder(),
        pending=pending,
        on_action=lambda action, item: actions.append((action, item.key)),
    )
    try:
        assert dialog._snooze_10.isEnabled()
        dialog._open_selected()
        assert actions == [("open", "important:today")]
        assert dialog._items.count() == 1

        dialog._snooze(10)
        assert actions[-1] == ("snooze:10", "important:today")
        assert dialog._selected_item() is None
    finally:
        dialog.deleteLater()


def test_close_today_hides_all_today_items_and_blocks_later_queue_entries(qapp):
    host = _ReminderHost()
    today_text = date.today().isoformat()
    tomorrow_text = (date.today() + timedelta(days=1)).isoformat()
    important = ReminderItem(
        "important:today",
        "important_day",
        "今日重要日子",
        "纪念日",
        date_text=today_text,
        ack_token=today_text,
    )
    same_day_health = ReminderItem(
        "health:rest",
        "health",
        "久坐提醒",
        "休息一下",
        date_text=today_text,
    )
    tomorrow = ReminderItem(
        "attendance:tomorrow",
        "attendance",
        "考勤提醒",
        "打卡",
        date_text=tomorrow_text,
    )
    host._pending_reminder_items = {
        item.key: item for item in (important, same_day_health, tomorrow)
    }

    host._handle_reminder_center_action("dismiss_all_today", important)

    assert host._dismissed_reminder_keys == {
        f"@date:{today_text}",
        important.key,
        same_day_health.key,
    }
    assert set(host._pending_reminder_items) == {tomorrow.key}
    assert host.acknowledged == [today_text]
    later_today = ReminderItem(
        "attendance:later",
        "attendance",
        "下班提醒",
        "记得打卡",
        date_text=today_text,
        ack_token="later-token",
    )
    host._queue_reminder_item(later_today)
    assert set(host._pending_reminder_items) == {tomorrow.key}
    assert host.acknowledged[-1] == "later-token"


def test_center_aggregates_all_five_reminder_sources(qapp, tmp_path):
    today = date.today()
    manager = ScheduleManager(tmp_path / "schedules.json")
    schedule = manager.add(
        title="项目评审",
        date=today.isoformat(),
        time="23:59",
        remind_minutes=30,
    )
    pending = [
        ReminderItem(
            "important", "important_day", "重要日子", "纪念日", date_text=today.isoformat()
        ),
        ReminderItem("attendance", "attendance", "考勤", "打卡", date_text=today.isoformat()),
        ReminderItem("rest", "health", "久坐", "休息", date_text=today.isoformat()),
        ReminderItem("water", "health", "喝水", "补水", date_text=today.isoformat()),
    ]
    dialog = ReminderCenterDialog(manager, _ScheduleReminder(), pending=pending)
    try:
        items = dialog._all_items()
        assert {item.category for item in items} == {
            "schedule",
            "important_day",
            "attendance",
            "health",
        }
        assert len(items) == 5
        assert any(item.schedule_id == schedule.id for item in items)
    finally:
        dialog.deleteLater()
