# coding: utf-8
"""本地 ICS 日历预览与导入。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QVBoxLayout,
)

from ...core.ics_import import ICSPreview, parse_ics
from ...core.schedule import ScheduleManager
from ..theme import ThemeBundle
from .base import fit_dialog_to_screen


class ICSImportDialog(QDialog):
    def __init__(
        self,
        manager: ScheduleManager,
        parent=None,
        bundle: ThemeBundle | None = None,
        path: str | None = None,
    ):
        super().__init__(parent)
        self._manager = manager
        self._path = path
        self.preview: ICSPreview | None = None
        self.imported_count = 0
        self.skipped_duplicates = 0
        self.setWindowTitle("导入本地日历")
        self.resize(560, 440)
        if bundle is not None:
            self.setFont(bundle.fonts.global_)
            self.setStyleSheet(bundle.dialog.qss_manage)

        layout = QVBoxLayout(self)
        self._summary = QLabel("选择本地 .ics 文件。仅导入普通日程，重复规则将跳过。", self)
        self._summary.setWordWrap(True)
        layout.addWidget(self._summary)
        self._items = QListWidget(self)
        layout.addWidget(self._items, 1)
        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._buttons.button(QDialogButtonBox.StandardButton.Open).setText("选择文件")
        self._buttons.button(QDialogButtonBox.StandardButton.Open).clicked.connect(
            self._choose_file
        )
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)
        fit_dialog_to_screen(self, (560, 440), minimum_size=(420, 340))
        if path:
            self.load_file(path)

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择本地日历", "", "iCalendar (*.ics)")
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> None:
        try:
            content = Path(path).read_text(encoding="utf-8-sig")
            self.preview = parse_ics(content)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            QMessageBox.warning(self, "无法读取日历", str(error))
            return
        self._path = path
        self._items.clear()
        for event in self.preview.events:
            when = event.date + (f" {event.time}" if event.time else " 全天")
            self._items.addItem(f"{when}  {event.title}")
        for reason in self.preview.skipped:
            self._items.addItem(f"跳过：{reason}")
        self._summary.setText(
            f"{Path(path).name}：可导入 {len(self.preview.events)} 条，"
            f"跳过 {len(self.preview.skipped)} 条。重复导入会自动去重。"
        )
        button = self._buttons.button(QDialogButtonBox.StandardButton.Open)
        button.setText("确认导入")
        try:
            button.clicked.disconnect(self._choose_file)
        except TypeError:
            pass
        button.clicked.connect(self._import_events)

    def _import_events(self) -> None:
        if self.preview is None:
            self._choose_file()
            return
        existing = {(item.date, item.time, item.title.casefold()) for item in self._manager.all()}
        entries = []
        seen = set(existing)
        for event in self.preview.events:
            key = (event.date, event.time, event.title.casefold())
            if key in seen:
                self.skipped_duplicates += 1
                continue
            seen.add(key)
            entries.append(
                {
                    "title": event.title,
                    "date": event.date,
                    "time": event.time,
                    "duration_minutes": event.duration_minutes,
                    "note": event.note,
                }
            )
        try:
            self._manager.add_many(entries)
        except (OSError, TypeError, ValueError) as error:
            QMessageBox.critical(self, "导入失败", str(error))
            return
        self.imported_count = len(entries)
        QMessageBox.information(
            self,
            "导入完成",
            f"已导入 {self.imported_count} 条，跳过重复 {self.skipped_duplicates} 条。",
        )
        self.accept()
