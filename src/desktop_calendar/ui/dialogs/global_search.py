# coding: utf-8
"""全局搜索对话框：跨日程、重要日子、心情和常用操作查找。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtWidgets import (
    QComboBox,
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
    date_text: str = ""
    tags: tuple[str, ...] = ()
    done: bool | None = None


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
        self._kind_filter = QComboBox(self)
        self._kind_filter.addItem("全部类型", "")
        for kind, label in (
            ("schedule", "日程"),
            ("task", "待办"),
            ("important_day", "重要日子"),
            ("mood", "心情"),
            ("action", "操作"),
        ):
            self._kind_filter.addItem(label, kind)
        self._kind_filter.currentIndexChanged.connect(self._apply_filter)
        layout.addWidget(self._kind_filter)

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
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        due_today = "@今天" in query
        due_week = "@本周" in query or "本周" in query
        unfinished = "未完成" in query
        done_only = "已完成" in query
        requested_tags = []
        for token in query.split():
            if token.startswith("#") and len(token) > 1:
                requested_tags.append(token[1:])
        for token in query.split():
            if token.startswith("#") or token in ("@今天", "@本周", "本周", "未完成", "已完成"):
                query = query.replace(token, " ")
        query = " ".join(query.split())
        kind = self._kind_filter.currentData()
        self._list.clear()
        self._visible_entries = []
        for entry in self._entries:
            if kind and entry.kind != kind:
                continue
            if due_today or due_week:
                try:
                    entry_day = date.fromisoformat(entry.date_text)
                except ValueError:
                    continue
                if due_today and entry_day != today:
                    continue
                if due_week and not week_start <= entry_day < week_start + timedelta(days=7):
                    continue
            if unfinished and entry.done is not False:
                continue
            if done_only and entry.done is not True:
                continue
            if requested_tags and not all(
                tag in {value.casefold() for value in entry.tags} for tag in requested_tags
            ):
                continue
            haystack = f"{entry.kind} {entry.title} {entry.subtitle}".casefold()
            if query and query not in haystack:
                continue
            self._visible_entries.append(entry)
            item = QListWidgetItem(f"{entry.title}\n{entry.subtitle}", self._list)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setSizeHint(QSize(0, 48))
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
