# coding: utf-8
"""未来日程提醒中心。"""

from __future__ import annotations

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
from desktop_calendar.core.schedule_reminder import ScheduleReminder, upcoming_reminders
from desktop_calendar.ui.theme import ThemeBundle

from .base import fit_dialog_to_screen


class ReminderCenterDialog(QDialog):
    def __init__(
        self,
        schedules: ScheduleManager,
        reminder: ScheduleReminder,
        parent=None,
        bundle: ThemeBundle | None = None,
    ):
        super().__init__(parent)
        self._schedules = schedules
        self._reminder = reminder
        self.setWindowTitle("提醒中心")
        scale = bundle.scale_factor if bundle is not None else 1.0
        size = (round(520 * scale), round(440 * scale))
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
        layout.addWidget(QLabel("未来 30 天内、带提醒设置的本地日程", self))
        self._items = QListWidget(self)
        self._items.itemSelectionChanged.connect(self._sync_actions)
        layout.addWidget(self._items, 1)

        actions = QHBoxLayout()
        self._open = QPushButton("打开日程", self)
        self._snooze_10 = QPushButton("延后 10 分钟", self)
        self._snooze_30 = QPushButton("延后 30 分钟", self)
        close = QPushButton("关闭", self)
        self._open.clicked.connect(self._open_selected)
        self._snooze_10.clicked.connect(lambda: self._snooze(10))
        self._snooze_30.clicked.connect(lambda: self._snooze(30))
        close.clicked.connect(self.accept)
        for button in (self._open, self._snooze_10, self._snooze_30, close):
            actions.addWidget(button)
        layout.addLayout(actions)
        self._reload()
        fit_dialog_to_screen(
            self,
            size,
            minimum_size=(round(400 * scale), round(300 * scale)),
        )

    def _reload(self) -> None:
        self._items.clear()
        for occurrence in upcoming_reminders(self._schedules):
            label = f"{occurrence.due_at:%m-%d %H:%M} 提醒 · {occurrence.title}" + (
                "（稍后提醒）" if occurrence.snoozed else f"（{occurrence.event_at:%H:%M}）"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, occurrence.schedule_id)
            self._items.addItem(item)
        self._sync_actions()

    def _selected_id(self) -> str | None:
        item = self._items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _sync_actions(self) -> None:
        enabled = self._selected_id() is not None
        self._open.setEnabled(enabled)
        self._snooze_10.setEnabled(enabled)
        self._snooze_30.setEnabled(enabled)

    def _snooze(self, minutes: int) -> None:
        schedule_id = self._selected_id()
        if schedule_id and self._reminder.snooze(schedule_id, minutes):
            self._reload()

    def _open_selected(self) -> None:
        schedule_id = self._selected_id()
        if not schedule_id:
            return
        opener = getattr(self.parent(), "_open_schedule_dialog_for", None)
        if callable(opener):
            opener(schedule_id)
        self.accept()
