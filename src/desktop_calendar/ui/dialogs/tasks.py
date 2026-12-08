# coding: utf-8
"""待办清单管理对话框。"""

from __future__ import annotations

from uuid import uuid4

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ...core.tasks import Subtask, TaskManager
from ...ui.theme import ThemeBundle
from .base import fit_dialog_to_screen


class _TaskEditor(QDialog):
    def __init__(self, manager: TaskManager, task=None, parent=None, list_id: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("编辑待办" if task else "新建待办")
        self._manager = manager
        layout = QFormLayout(self)
        self.task_list = QComboBox(self)
        for task_list in manager.lists():
            self.task_list.addItem(task_list.name, task_list.id)
        selected_list = task.list_id if task else list_id
        if selected_list:
            self.task_list.setCurrentIndex(self.task_list.findData(selected_list))
        self.title = QLineEdit(task.title if task else "", self)
        self.due_date = QLineEdit(task.due_date if task else "", self)
        self.due_date.setPlaceholderText("YYYY-MM-DD（可选）")
        self.description = QPlainTextEdit(task.description if task else "", self)
        self.priority = QComboBox(self)
        for value, label in (("low", "低"), ("normal", "普通"), ("high", "高")):
            self.priority.addItem(label, value)
        self.tags = QLineEdit(", ".join(task.tags) if task else "", self)
        self.subtasks = QPlainTextEdit(self)
        self.subtasks.setPlaceholderText("每行一个子任务")
        if task:
            self.priority.setCurrentIndex(self.priority.findData(task.priority))
            self.subtasks.setPlainText("\n".join(item.title for item in task.subtasks))
        layout.addRow("清单", self.task_list)
        layout.addRow("标题", self.title)
        layout.addRow("截止日期", self.due_date)
        layout.addRow("说明", self.description)
        layout.addRow("优先级", self.priority)
        layout.addRow("标签（逗号分隔）", self.tags)
        layout.addRow("子任务", self.subtasks)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        self._task = task

    def values(self) -> dict:
        old_subtasks: dict[str, list[Subtask]] = {}
        if self._task:
            for item in self._task.subtasks:
                old_subtasks.setdefault(item.title, []).append(item)
        subtasks = []
        for raw in self.subtasks.toPlainText().splitlines():
            title = raw.strip()
            if not title:
                continue
            previous_items = old_subtasks.get(title, [])
            previous = previous_items.pop(0) if previous_items else None
            subtasks.append(previous if previous else Subtask(uuid4().hex[:12], title))
        return {
            "list_id": self.task_list.currentData(),
            "title": self.title.text().strip(),
            "due_date": self.due_date.text().strip(),
            "description": self.description.toPlainText().strip(),
            "priority": self.priority.currentData(),
            "tags": [tag.strip().lstrip("#") for tag in self.tags.text().split(",") if tag.strip()],
            "subtasks": subtasks,
        }


class TasksDialog(QDialog):
    def __init__(self, manager: TaskManager, parent=None, bundle: ThemeBundle | None = None):
        super().__init__(parent)
        self._manager = manager
        self.setWindowTitle("待办清单")
        self.resize(620, 480)
        if bundle is not None:
            self.setFont(bundle.fonts.global_)
            self.setStyleSheet(bundle.dialog.qss_manage)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("清单", self))
        self._lists = QComboBox(self)
        self._lists.currentIndexChanged.connect(self._refresh)
        top.addWidget(self._lists, 1)
        self._add_list = QPushButton("新建清单", self)
        self._add_list.clicked.connect(self._create_list)
        top.addWidget(self._add_list)
        root.addLayout(top)
        self._stats = QLabel(self)
        root.addWidget(self._stats)
        self._items = QListWidget(self)
        self._items.itemDoubleClicked.connect(lambda _item: self._edit_task())
        root.addWidget(self._items, 1)
        root.addWidget(QLabel("子任务", self))
        self._subtasks = QListWidget(self)
        self._subtasks.setMaximumHeight(110)
        self._subtasks.itemChanged.connect(self._toggle_subtask)
        root.addWidget(self._subtasks)
        actions = QHBoxLayout()
        self._add = QPushButton("新建待办", self)
        self._edit = QPushButton("编辑", self)
        self._toggle = QPushButton("标记完成", self)
        self._delete = QPushButton("删除", self)
        close = QPushButton("关闭", self)
        self._add.clicked.connect(self._create_task)
        self._edit.clicked.connect(self._edit_task)
        self._toggle.clicked.connect(self._toggle_task)
        self._delete.clicked.connect(self._delete_task)
        close.clicked.connect(self.accept)
        for button in (self._add, self._edit, self._toggle, self._delete, close):
            actions.addWidget(button)
        root.addLayout(actions)
        self._items.currentItemChanged.connect(self._selection_changed)
        self._refresh_lists()
        fit_dialog_to_screen(self, (620, 480), minimum_size=(420, 340))

    def _selected_list_id(self) -> str:
        return self._lists.currentData()

    def _selected_task_id(self) -> str | None:
        item = self._items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def select_task(self, task_id: str) -> None:
        for row in range(self._items.count()):
            item = self._items.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == task_id:
                self._items.setCurrentItem(item)
                self._items.scrollToItem(item)
                return

    def _refresh_lists(self) -> None:
        selected = self._selected_list_id()
        self._lists.blockSignals(True)
        self._lists.clear()
        for task_list in self._manager.lists():
            self._lists.addItem(task_list.name, task_list.id)
        index = self._lists.findData(selected) if selected else -1
        self._lists.setCurrentIndex(index if index >= 0 else 0)
        self._lists.blockSignals(False)
        self._refresh()

    def _refresh(self, *_args) -> None:
        selected_task_id = self._selected_task_id()
        self._items.clear()
        self._subtasks.blockSignals(True)
        self._subtasks.clear()
        list_id = self._selected_list_id()
        tasks = self._manager.tasks(list_id) if list_id else []
        for task in tasks:
            subtasks_done = sum(item.done for item in task.subtasks)
            label = f"{'✓' if task.done else '○'} [{task.priority}] {task.title}"
            if task.tags:
                label += "  #" + " #".join(task.tags)
            if task.subtasks:
                label += f"  · 子任务 {subtasks_done}/{len(task.subtasks)}"
            if task.description:
                label += f"\n{task.description}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, task.id)
            if task.done:
                item.setForeground(self.palette().color(self.foregroundRole()))
            self._items.addItem(item)
        if selected_task_id:
            for row in range(self._items.count()):
                item = self._items.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == selected_task_id:
                    self._items.setCurrentItem(item)
                    break
        self._show_subtasks()
        done, total = self._manager.completion_stats(list_id)
        self._stats.setText(f"完成 {done}/{total}")
        self._sync_actions()

    def _show_subtasks(self) -> None:
        self._subtasks.blockSignals(True)
        self._subtasks.clear()
        task_id = self._selected_task_id()
        task = self._manager.get(task_id or "")
        if task is not None:
            for subtask in task.subtasks:
                item = QListWidgetItem(subtask.title)
                item.setData(Qt.ItemDataRole.UserRole, subtask.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if subtask.done else Qt.CheckState.Unchecked
                )
                self._subtasks.addItem(item)
        self._subtasks.blockSignals(False)

    def _selection_changed(self, *_args) -> None:
        self._show_subtasks()
        self._sync_actions()

    def _sync_actions(self, *_args) -> None:
        enabled = self._selected_task_id() is not None
        self._edit.setEnabled(enabled)
        self._toggle.setEnabled(enabled)
        self._delete.setEnabled(enabled)
        task = self._manager.get(self._selected_task_id() or "")
        self._toggle.setText("撤销完成" if task and task.done else "标记完成")

    def _create_list(self) -> None:
        from PyQt6.QtWidgets import QInputDialog

        name, accepted = QInputDialog.getText(self, "新建清单", "清单名称")
        if not accepted:
            return
        try:
            self._manager.add_list(name)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "保存失败", str(error))
            return
        self._refresh_lists()
        self._lists.setCurrentIndex(self._lists.count() - 1)

    def _create_task(self) -> None:
        if not self._selected_list_id():
            return
        dialog = _TaskEditor(self._manager, parent=self, list_id=self._selected_list_id())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        if not values["title"]:
            QMessageBox.warning(self, "提示", "请输入任务标题。")
            return
        try:
            self._manager.add_task(**values)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "保存失败", str(error))
            return
        self._refresh()

    def _edit_task(self) -> None:
        task = self._manager.get(self._selected_task_id() or "")
        if task is None:
            return
        dialog = _TaskEditor(self._manager, task, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        if not values["title"]:
            QMessageBox.warning(self, "提示", "请输入任务标题。")
            return
        try:
            self._manager.update_task(task.id, **values)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "保存失败", str(error))
            return
        self._refresh()

    def _toggle_task(self) -> None:
        task_id = self._selected_task_id()
        if task_id:
            try:
                self._manager.toggle_done(task_id)
            except OSError as error:
                QMessageBox.critical(self, "保存失败", str(error))
                return
            self._refresh()

    def _toggle_subtask(self, item: QListWidgetItem) -> None:
        task_id = self._selected_task_id()
        subtask_id = item.data(Qt.ItemDataRole.UserRole)
        if not task_id or not subtask_id:
            return
        try:
            self._manager.toggle_subtask(task_id, subtask_id)
        except OSError as error:
            QMessageBox.critical(self, "保存失败", str(error))
            self._refresh()
            return
        self._refresh()

    def _delete_task(self) -> None:
        task_id = self._selected_task_id()
        if (
            task_id
            and QMessageBox.question(self, "删除待办", "确定删除选中的待办？")
            == QMessageBox.StandardButton.Yes
        ):
            try:
                self._manager.remove_task(task_id)
            except OSError as error:
                QMessageBox.critical(self, "保存失败", str(error))
                return
            self._refresh()
