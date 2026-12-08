# coding: utf-8
"""统一展示未来日程提醒与当前待处理提醒。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from desktop_calendar.core.schedule import ScheduleManager
from desktop_calendar.core.schedule_reminder import (
    ScheduleReminder,
    UpcomingReminder,
    upcoming_reminders,
)
from desktop_calendar.ui.theme import ThemeBundle
from desktop_calendar.utils.datetime_format import format_datetime, format_time

from .base import fit_dialog_to_screen


@dataclass(frozen=True)
class ReminderItem:
    key: str
    category: str
    title: str
    subtitle: str
    schedule_id: str = ""
    date_text: str = ""
    ack_token: str = ""
    payload: object = None


def _schedule_item(occurrence: UpcomingReminder) -> ReminderItem:
    return ReminderItem(
        key=f"schedule:{occurrence.schedule_id}:{occurrence.event_at.date().isoformat()}",
        category="schedule",
        title=occurrence.title,
        subtitle=(
            f"{format_datetime(occurrence.due_at)} 提醒 · "
            f"{format_time(occurrence.event_at.time())}"
            + ("（稍后提醒）" if occurrence.snoozed else "")
        ),
        schedule_id=occurrence.schedule_id,
        date_text=occurrence.event_at.date().isoformat(),
    )


class ReminderCenterDialog(QDialog):
    def __init__(
        self,
        schedules: ScheduleManager,
        reminder: ScheduleReminder,
        parent=None,
        bundle: ThemeBundle | None = None,
        *,
        pending: list[ReminderItem] | None = None,
        dismissed: set[str] | None = None,
        on_action=None,
    ):
        super().__init__(parent)
        self._schedules = schedules
        self._reminder = reminder
        self._pending = list(pending or [])
        self._dismissed = set(dismissed or ())
        self._on_action = on_action
        self.setWindowTitle("提醒中心")
        scale = bundle.scale_factor if bundle is not None else 1.0
        size = (round(560 * scale), round(480 * scale))
        self.resize(*size)
        if bundle is not None:
            self.setFont(bundle.fonts.global_)
            self.setStyleSheet(bundle.dialog.qss_manage)

        layout = QVBoxLayout(self)
        if bundle is not None:
            layout.setContentsMargins(
                bundle.dialog.margin,
                bundle.dialog.margin,
                bundle.dialog.margin,
                bundle.dialog.margin,
            )
            layout.setSpacing(bundle.dialog.spacing)
        layout.addWidget(QLabel("日程、重要日子、考勤和健康提醒", self))
        self._items = QListWidget(self)
        self._items.itemSelectionChanged.connect(self._sync_actions)
        layout.addWidget(self._items, 1)

        actions = QHBoxLayout()
        self._open = QPushButton("打开", self)
        self._snooze_10 = QPushButton("延后 10 分钟", self)
        self._snooze_30 = QPushButton("延后 30 分钟", self)
        self._handled = QPushButton("标记已处理", self)
        self._dismiss_today = QPushButton("关闭今天", self)
        close = QPushButton("关闭", self)
        self._open.clicked.connect(self._open_selected)
        self._snooze_10.clicked.connect(lambda: self._snooze(10))
        self._snooze_30.clicked.connect(lambda: self._snooze(30))
        self._handled.clicked.connect(lambda: self._act("handled"))
        self._dismiss_today.clicked.connect(lambda: self._act("dismiss_today"))
        close.clicked.connect(self.accept)
        for button in (
            self._open,
            self._snooze_10,
            self._snooze_30,
            self._handled,
            self._dismiss_today,
            close,
        ):
            actions.addWidget(button)
        layout.addLayout(actions)
        self._reload()
        fit_dialog_to_screen(self, size, minimum_size=(420, 340))

    def _all_items(self) -> list[ReminderItem]:
        pending_by_key = {item.key: item for item in self._pending}
        for occurrence in upcoming_reminders(self._schedules):
            item = _schedule_item(occurrence)
            pending_by_key[item.key] = item
        return sorted(
            (
                item
                for item in pending_by_key.values()
                if item.key not in self._dismissed
                and f"@date:{item.date_text}" not in self._dismissed
            ),
            key=lambda item: (item.date_text, item.subtitle, item.title.casefold()),
        )

    def _reload(self) -> None:
        selected = self._selected_key()
        self._items.clear()
        for reminder in self._all_items():
            item = QListWidgetItem(f"{reminder.title}\n{reminder.subtitle}")
            item.setData(Qt.ItemDataRole.UserRole, reminder)
            self._items.addItem(item)
            if reminder.key == selected:
                self._items.setCurrentItem(item)
        if self._items.count() and self._items.currentRow() < 0:
            self._items.setCurrentRow(0)
        if not self._items.count():
            self._items.addItem("当前没有待处理或近期日程提醒。")
        self._sync_actions()

    def _selected_item(self) -> ReminderItem | None:
        item = self._items.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, ReminderItem) else None

    def _selected_key(self) -> str:
        item = self._selected_item()
        return item.key if item else ""

    def _sync_actions(self) -> None:
        selected = self._selected_item()
        enabled = selected is not None
        for button in (self._open, self._handled, self._dismiss_today):
            button.setEnabled(enabled)
        can_snooze = enabled and selected.category in (
            "schedule",
            "important_day",
            "health",
            "attendance",
        )
        self._snooze_10.setEnabled(can_snooze)
        self._snooze_30.setEnabled(can_snooze)

    def _act(self, action: str) -> None:
        item = self._selected_item()
        if item is None:
            return
        if action == "open":
            if self._on_action is not None:
                self._on_action(action, item)
            return
        if action == "dismiss_today" and self._on_action is not None:
            self._on_action("dismiss_all_today", item)
            today = date.today().isoformat()
            self._dismissed.add(f"@date:{today}")
            self._dismissed.update(
                entry.key for entry in self._all_items() if entry.date_text == today
            )
        else:
            if self._on_action is not None:
                self._on_action(action, item)
            self._dismissed.add(item.key)
        self._reload()

    def _snooze(self, minutes: int) -> None:
        item = self._selected_item()
        if item is None:
            return
        if item.category == "schedule" and not self._reminder.snooze(item.schedule_id, minutes):
            return
        if self._on_action is not None:
            self._on_action(f"snooze:{minutes}", item)
        self._dismissed.add(item.key)
        self._reload()

    def _open_selected(self) -> None:
        self._act("open")
