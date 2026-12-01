# coding: utf-8
"""全局搜索对话框：跨日程、重要日子、心情和常用操作查找。"""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from ...config.i18n import tr
from ..theme import ThemeBundle
from .base import fit_dialog_to_screen


@dataclass(frozen=True)
class SearchEntry:
    kind: str
    title: str
    subtitle: str
    payload: object = ""


class GlobalSearchDialog(QDialog):
    """输入关键词过滤，回车/双击执行当前结果。"""

    def __init__(self, entries, parent=None, bundle: ThemeBundle | None = None):
        super().__init__(parent)
        self._entries = list(entries)
        self._visible_entries: list[SearchEntry] = []
        self.selected_entry: SearchEntry | None = None
        self.setWindowTitle(tr("search.title"))
        if bundle is not None:
            self.resize(round(480 * bundle.scale_factor), round(420 * bundle.scale_factor))
            self.setStyleSheet(bundle.dialog.qss_manage)
        else:
            self.resize(480, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        self._search = QLineEdit(self)
        self._search.setPlaceholderText(tr("search.placeholder"))
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._apply_filter)
        self._search.returnPressed.connect(self._choose_current)
        self._search.installEventFilter(self)
        layout.addWidget(self._search)

        self._list = QListWidget(self)
        self._list.setWordWrap(True)
        self._list.setSpacing(2)
        self._list.itemActivated.connect(lambda _item: self._choose_current())
        layout.addWidget(self._list, 1)

        self._hint = QLabel(tr("search.hint"), self)
        self._hint.setObjectName("search_hint")
        layout.addWidget(self._hint)
        self._apply_filter()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._search and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Down:
                self._move(1)
                return True
            if event.key() == Qt.Key.Key_Up:
                self._move(-1)
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(obj, event)

    def _move(self, step: int) -> None:
        if self._list.count() == 0:
            return
        row = self._list.currentRow()
        row = max(0, min(self._list.count() - 1, row + step))
        self._list.setCurrentRow(row)

    def _apply_filter(self, *_args) -> None:
        query = self._search.text().strip().casefold()
        self._list.clear()
        self._visible_entries = []
        for entry in self._entries:
            haystack = f"{entry.kind} {entry.title} {entry.subtitle}".casefold()
            if query and query not in haystack:
                continue
            self._visible_entries.append(entry)
            item = QListWidgetItem(f"{entry.title}\n{entry.subtitle}", self._list)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setSizeHint(QSize(0, 48))
            if len(self._visible_entries) >= 80:
                break
        if self._visible_entries:
            self._list.setCurrentRow(0)
        self._hint.setText(
            tr("search.count").format(count=len(self._visible_entries))
            if query
            else tr("search.hint")
        )

    def _choose_current(self) -> None:
        item = self._list.currentItem()
        if item is None:
            return
        self.selected_entry = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if hasattr(self, "_search"):
            self._search.setFocus()
        fit_dialog_to_screen(self, (480, 420), minimum_size=(360, 300))
