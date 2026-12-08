# coding: utf-8
"""置顶迷你日历与当日日程速览。"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCalendarWidget, QDialog, QLabel, QListWidget, QVBoxLayout

from desktop_calendar.core.schedule import ScheduleManager
from desktop_calendar.ui.theme import ThemeBundle

from .base import fit_dialog_to_screen


class MiniCalendarDialog(QDialog):
    def __init__(
        self,
        schedules: ScheduleManager,
        parent=None,
        bundle: ThemeBundle | None = None,
    ):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self._schedules = schedules
        self._bundle = bundle
        self.setWindowTitle("迷你日历")
        scale = bundle.scale_factor if bundle is not None else 1.0
        self.resize(round(320 * scale), round(390 * scale))
        self.apply_theme(bundle)
        layout = QVBoxLayout(self)
        if bundle is not None:
            layout.setContentsMargins(
                bundle.dialog.margin,
                bundle.dialog.margin,
                bundle.dialog.margin,
                bundle.dialog.margin,
            )
            layout.setSpacing(bundle.dialog.spacing)
        self._calendar = QCalendarWidget(self)
        self._calendar.setGridVisible(True)
        self._calendar.selectionChanged.connect(self._refresh_day)
        layout.addWidget(self._calendar)
        layout.addWidget(QLabel("当日日程", self))
        self._events = QListWidget(self)
        layout.addWidget(self._events, 1)
        self._refresh_day()
        fit_dialog_to_screen(
            self,
            (round(320 * scale), round(390 * scale)),
            minimum_size=(round(280 * scale), round(320 * scale)),
        )

    def apply_theme(self, bundle: ThemeBundle | None) -> None:
        self._bundle = bundle
        if bundle is not None:
            self.setFont(bundle.fonts.global_)
            self.setStyleSheet(bundle.dialog.qss_manage + bundle.qss.calendar)

    def _refresh_day(self) -> None:
        day = self._calendar.selectedDate().toPyDate()
        self._events.clear()
        for schedule in self._schedules.on(day):
            marker = "（订阅，只读）" if schedule.read_only else ""
            self._events.addItem(f"{schedule.time_range}  {schedule.title}{marker}")

    def closeEvent(self, event) -> None:
        parent = self.parent()
        selected = self._calendar.selectedDate()
        if (
            parent is not None
            and not getattr(parent, "_quitting", False)
            and hasattr(parent, "cal")
        ):
            parent.cal.setSelectedDate(selected)
            parent.show_normal()
        super().closeEvent(event)
