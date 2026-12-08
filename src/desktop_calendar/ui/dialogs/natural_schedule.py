# coding: utf-8
"""自然语言日程解析与保存前预览。"""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from ...core.natural_language import parse_natural_schedule
from ...core.schedule import ScheduleManager
from ...utils.datetime_format import format_date
from ..theme import ThemeBundle
from .base import fit_dialog_to_screen


class NaturalScheduleDialog(QDialog):
    def __init__(
        self,
        manager: ScheduleManager,
        parent=None,
        *,
        bundle: ThemeBundle | None = None,
        base_date: date | None = None,
    ):
        super().__init__(parent)
        self._manager = manager
        self._base_date = base_date or date.today()
        self.created_schedule_id: str | None = None
        self.setWindowTitle("自然语言快速创建日程")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_manage)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("输入日期、时间、重复规则、提醒和标题，例如：", self))
        layout.addWidget(QLabel("明天下午3点 和客户复盘 提前30分钟提醒", self))
        self._input = QLineEdit(self)
        self._input.setPlaceholderText("例如：每周一上午9点 团队例会")
        self._input.textChanged.connect(self._update_preview)
        layout.addWidget(self._input)
        self._preview = QLabel("输入日程内容后会在这里显示解析结果。", self)
        self._preview.setWordWrap(True)
        layout.addWidget(self._preview)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._save = buttons.button(QDialogButtonBox.StandardButton.Save)
        self._save.setText("确认并创建")
        self._save.setEnabled(False)
        buttons.accepted.connect(self._create)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        fit_dialog_to_screen(self, (480, 250), minimum_size=(360, 220))

    def _parsed(self):
        return parse_natural_schedule(self._input.text(), base_date=self._base_date)

    def _update_preview(self, *_args) -> None:
        parsed = self._parsed()
        self._save.setEnabled(parsed is not None)
        if parsed is None:
            self._preview.setText("无法识别完整日程。请检查标题、日期和时间后再创建。")
            return
        repeat = {
            "none": "不重复",
            "daily": "每天",
            "weekly": "每周",
            "monthly": "每月",
            "yearly": "每年",
        }[parsed.repeat]
        self._preview.setText(
            f"预览：{parsed.title}\n"
            f"日期：{format_date(parsed.date)}\n"
            f"时间：{parsed.time or '全天'}\n"
            f"重复：{repeat}\n"
            f"提醒：{f'提前 {parsed.remind_minutes} 分钟' if parsed.remind_minutes else '不提醒'}"
        )

    def _create(self) -> None:
        parsed = self._parsed()
        if parsed is None:
            return
        try:
            schedule = self._manager.add(
                title=parsed.title,
                date=parsed.date.isoformat(),
                time=parsed.time,
                repeat=parsed.repeat,
                remind_minutes=parsed.remind_minutes,
            )
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.critical(self, "创建失败", f"无法创建日程：{error}")
            return
        self.created_schedule_id = schedule.id
        self.accept()
