# coding: utf-8
"""月度 / 年度回顾：聚合专注、考勤、心情、日程和重要日子。"""

from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...config.i18n import tr
from ...core.mood import MOOD_CHOICES, MOOD_EMOJI
from ...core.review import ReviewData, month_review, year_review
from ..theme import ThemeBundle
from .base import fit_dialog_to_screen


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


class _ReviewBars(QWidget):
    def __init__(self, bundle: ThemeBundle, parent=None) -> None:
        super().__init__(parent)
        self._bundle = bundle
        self._labels: list[str] = []
        self._values: list[int] = []
        self.setMinimumHeight(132)

    def set_data(self, labels, values) -> None:
        self._labels = list(labels)
        self._values = list(values)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._values or max(self._values, default=0) <= 0:
            painter.setPen(QColor(self._bundle.resolver.color("normal_lunar_color")))
            painter.setFont(QFont(self._bundle.fonts.global_))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("review.no_focus"))
            return
        colors = self._bundle.calendar_colors
        accent = QColor(colors["today_bg"])
        muted = QColor(self._bundle.resolver.color("normal_lunar_color"))
        text = QColor(self._bundle.resolver.color("dialog_text"))
        width = self.width() / max(1, len(self._values))
        label_h = 18
        bar_area = self.height() - label_h - 18
        max_value = max(self._values, default=1) or 1
        font = QFont(self._bundle.fonts.global_)
        font.setPixelSize(max(9, round(10 * self._bundle.scale_factor)))
        painter.setFont(font)
        for index, value in enumerate(self._values):
            bar_w = max(8.0, width - 8)
            height = 0 if value <= 0 else max(4.0, bar_area * value / max_value)
            if height:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(accent)
                painter.drawRoundedRect(
                    QRectF(index * width + 4, bar_area - height, bar_w, height), 4, 4
                )
                painter.setPen(text)
                painter.drawText(
                    QRectF(index * width, 0, width, max(14, bar_area - height)),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                    str(value),
                )
            painter.setPen(muted)
            painter.drawText(
                QRectF(index * width, bar_area + 2, width, label_h),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                self._labels[index] if index < len(self._labels) else "",
            )
        painter.end()


class ReviewDialog(QDialog):
    _SIZE_SCALE = 0.80

    def __init__(
        self,
        *,
        focus_log,
        mood_store,
        attendance_store,
        schedule_manager,
        important_days,
        bundle: ThemeBundle,
        selected_date: date | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._focus_log = focus_log
        self._mood_store = mood_store
        self._attendance_store = attendance_store
        self._schedule_manager = schedule_manager
        self._important_days = important_days
        self._bundle = bundle
        today = selected_date or date.today()
        self._year = today.year
        self._month = today.month
        self._mode = "month"
        self._data: ReviewData | None = None

        self.setWindowTitle(tr("review.title"))
        preferred = round(600 * bundle.scale_factor * self._SIZE_SCALE)
        self.resize(preferred, preferred)
        self.setStyleSheet(bundle.dialog.qss_standard)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        self._prev = QPushButton("<")
        self._prev.setFixedWidth(round(34 * bundle.scale_factor))
        self._next = QPushButton(">")
        self._next.setFixedWidth(round(34 * bundle.scale_factor))
        self._title = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._title.setStyleSheet(f"font-size:{round(18 * bundle.scale_factor)}px;font-weight:600;")
        self._mode = "month"
        self._mode_combo = QComboBox()
        self._mode_combo.addItem(tr("review.month"), "month")
        self._mode_combo.addItem(tr("review.year"), "year")
        self._mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self._prev.clicked.connect(lambda: self._step(-1))
        self._next.clicked.connect(lambda: self._step(1))
        header.addWidget(self._prev)
        header.addWidget(self._title, 1)
        header.addWidget(self._next)
        header.addWidget(self._mode_combo)
        root.addLayout(header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        self._content = QVBoxLayout(content)
        self._content.setContentsMargins(2, 2, 2, 2)
        self._content.setSpacing(10)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        cards = QGridLayout()
        self._focus_card = self._make_card(tr("review.focus"))
        self._attendance_card = self._make_card(tr("review.attendance"))
        self._mood_card = self._make_card(tr("review.mood"))
        self._schedule_card = self._make_card(tr("review.schedule"))
        for index, card in enumerate(
            (self._focus_card, self._attendance_card, self._mood_card, self._schedule_card)
        ):
            cards.addWidget(card, index // 2, index % 2)
        self._content.addLayout(cards)

        self._focus_title = QLabel(tr("review.focus_chart"))
        self._focus_title.setStyleSheet("font-weight:600;")
        self._content.addWidget(self._focus_title)
        self._bars = _ReviewBars(bundle)
        self._content.addWidget(self._bars)

        self._attendance_detail = QLabel()
        self._attendance_detail.setWordWrap(True)
        self._content.addWidget(self._attendance_detail)

        self._mood_detail = QLabel()
        self._mood_detail.setWordWrap(True)
        self._content.addWidget(self._mood_detail)

        self._important_title = QLabel(tr("review.important"))
        self._important_title.setStyleSheet("font-weight:600;")
        self._content.addWidget(self._important_title)
        self._important_detail = QLabel()
        self._important_detail.setWordWrap(True)
        self._content.addWidget(self._important_detail)
        self._insight_title = QLabel("趋势与建议")
        self._insight_title.setStyleSheet("font-weight:600;")
        self._content.addWidget(self._insight_title)
        self._insight_detail = QLabel()
        self._insight_detail.setWordWrap(True)
        self._content.addWidget(self._insight_detail)
        self._content.addStretch(1)

        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_button = close_box.button(QDialogButtonBox.StandardButton.Close)
        if close_button is not None:
            close_button.setText("关闭")
        close_box.rejected.connect(self.reject)
        root.addWidget(close_box)
        self._refresh()

    def _make_card(self, title: str) -> QFrame:
        card = QFrame(self)
        card.setObjectName("review_card")
        card.setStyleSheet(
            f"QFrame#review_card {{ background:{self._bundle.resolver.color('input_bg')};"
            f" border:1px solid {self._bundle.resolver.color('border_color')};"
            f" border-radius:10px; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        heading = QLabel(title)
        heading.setStyleSheet(
            f"font-size:{round(11 * self._bundle.scale_factor)}px;"
            f"color:{self._bundle.resolver.color('normal_lunar_color')};"
        )
        value = QLabel()
        value.setStyleSheet(f"font-size:{round(22 * self._bundle.scale_factor)}px;font-weight:600;")
        sub = QLabel()
        sub.setStyleSheet(
            f"font-size:{round(11 * self._bundle.scale_factor)}px;"
            f"color:{self._bundle.resolver.color('normal_lunar_color')};"
        )
        layout.addWidget(heading)
        layout.addWidget(value)
        layout.addWidget(sub)
        card._value = value
        card._sub = sub
        return card

    def _on_mode_changed(self, _index: int) -> None:
        mode = self._mode_combo.currentData()
        self._mode = mode if mode in ("month", "year") else "month"
        self._refresh()

    def _step(self, delta: int) -> None:
        if self._mode == "month":
            self._year, self._month = _shift_month(self._year, self._month, delta)
        else:
            self._year += delta
        self._refresh()

    def _refresh(self) -> None:
        mode = self._mode if isinstance(self._mode, str) else "month"
        if mode == "year":
            data = year_review(
                self._year,
                focus_log=self._focus_log,
                mood_store=self._mood_store,
                attendance_store=self._attendance_store,
                schedule_manager=self._schedule_manager,
                important_days=self._important_days,
            )
        else:
            data = month_review(
                self._year,
                self._month,
                focus_log=self._focus_log,
                mood_store=self._mood_store,
                attendance_store=self._attendance_store,
                schedule_manager=self._schedule_manager,
                important_days=self._important_days,
            )
        self._data = data
        self._title.setText(data.title)
        minutes = data.focus_minutes
        self._focus_card._value.setText(tr("review.focus_value").format(n=data.focus_count))
        self._focus_card._sub.setText(
            tr("review.focus_minutes").format(h=minutes // 60, m=minutes % 60)
        )
        self._attendance_card._value.setText(
            tr("review.attendance_value").format(n=data.attendance_days)
        )
        self._attendance_card._sub.setText(tr("review.workdays").format(n=data.attendance_workdays))
        self._mood_card._value.setText(tr("review.mood_value").format(n=data.mood_total))
        top = max(data.mood_counts.items(), key=lambda item: item[1], default=("", 0))
        self._mood_card._sub.setText(
            tr(f"mood.option.{top[0]}") if top[1] else tr("review.mood_empty")
        )
        self._schedule_card._value.setText(
            tr("review.schedule_value").format(n=data.schedule_total)
        )
        self._schedule_card._sub.setText(tr("review.done").format(n=data.schedule_done))
        self._bars.set_data(
            [label for label, _ in data.focus_buckets],
            [value for _, value in data.focus_buckets],
        )
        self._attendance_detail.setText(
            tr("review.attendance_detail").format(
                days=data.attendance_days,
                workdays=data.attendance_workdays,
                overtime=data.attendance_overtime,
                late=data.attendance_late,
                early=data.attendance_early,
            )
        )
        mood_parts = [
            f"{MOOD_EMOJI[mood]} {data.mood_counts.get(mood, 0)}"
            for mood in MOOD_CHOICES
            if data.mood_counts.get(mood, 0)
        ]
        self._mood_detail.setText("   ".join(mood_parts) if mood_parts else tr("review.mood_empty"))
        if data.important_items:
            lines = [
                f"{day.month:02d}/{day.day:02d}  {name}" for name, day in data.important_items[:8]
            ]
            self._important_detail.setText("\n".join(lines))
        else:
            self._important_detail.setText(tr("review.none_important"))
        self._insight_detail.setText("\n".join(f"• {item}" for item in data.insights))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        preferred = round(600 * self._bundle.scale_factor * self._SIZE_SCALE)
        minimum = round(420 * self._bundle.scale_factor * self._SIZE_SCALE)
        fit_dialog_to_screen(
            self,
            (preferred, preferred),
            minimum_size=(minimum, minimum),
        )
