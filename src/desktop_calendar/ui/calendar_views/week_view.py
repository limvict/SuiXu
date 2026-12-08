# coding: utf-8
"""周视图：7 天时间轴，按小时定位日程块。"""

from __future__ import annotations

from PyQt6.QtCore import QDate, QPointF, QRectF, QSizeF, Qt, QTime, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QLineEdit

from desktop_calendar.config.i18n import tr
from desktop_calendar.core.mood import MOOD_EMOJI
from desktop_calendar.core.schedule import ScheduleManager
from desktop_calendar.ui.calendar_wallpaper import draw_wallpaper
from desktop_calendar.ui.calendar_widget import LunarCalendarWidget
from desktop_calendar.ui.theme import ThemeBundle
from desktop_calendar.ui.theme.bundle import LAYOUT
from desktop_calendar.utils.datetime_format import QT_DATE_FORMAT
from desktop_calendar.utils.logging_setup import get_logger

from .common import _SCHEDULE_DEFAULT, _WEEKDAY_NAMES, CalendarViewBase, week_start

logger = get_logger()

_TIME_START_MIN = 6 * 60
_TIME_END_MIN = 24 * 60
_ALL_DAY_HEIGHT = 18


class _QuickCreateEdit(QLineEdit):
    cancelled = pyqtSignal()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class CalendarWeekView(CalendarViewBase):
    date_selected = pyqtSignal(QDate)
    schedule_created = pyqtSignal(str, str, int, str)
    schedule_moved = pyqtSignal(str, str, str, int)
    schedule_edit_requested = pyqtSignal(str)
    _FONT_MIN = 7.0

    def __init__(
        self,
        calendar: LunarCalendarWidget,
        schedule_manager: ScheduleManager,
        bundle: ThemeBundle,
        parent=None,
    ):
        super().__init__(calendar, bundle, parent)
        self._schedule_manager = schedule_manager
        self.setMinimumHeight(LAYOUT["week_view_min_height"])
        self._block_hits: list[tuple[QRectF, object, QDate]] = []
        self._drag_mode: str | None = None
        self._drag_schedule = None
        self._drag_date = None
        self._drag_start = 0
        self._drag_duration = 0
        self._drag_offset = 0
        self._drag_press_x = 0.0
        self._drag_press_y = 0.0
        self._drag_moved = False
        self._preview_rect = None
        self._quick_date = ""
        self._quick_time = ""
        self._quick_duration = 30
        self._editor = _QuickCreateEdit(self)
        self._editor.setObjectName("week_quick_create")
        self._editor.setPlaceholderText("标题，回车创建")
        self._editor.setMaxLength(80)
        self._editor.setStyleSheet(
            f"QLineEdit {{ background: {bundle.resolver.color('input_bg')};"
            f" color: {bundle.resolver.color('dialog_text')};"
            f" border: 1px solid {bundle.resolver.color('today_bg')};"
            " border-radius: 4px; padding: 2px 6px; }"
        )
        self._editor.hide()
        self._editor.returnPressed.connect(self._commit_quick_create)
        self._editor.cancelled.connect(self._cancel_quick_create)
        self._editor.editingFinished.connect(self._cancel_quick_create)

    def _schedules_for(self, day: QDate):
        try:
            return self._schedule_manager.on(day.toPyDate())
        except (OSError, ValueError, TypeError):
            logger.exception("读取周视图日程失败 date=%s", day.toString(QT_DATE_FORMAT))
            return []

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = self._calendar.selectedDate()
        start = week_start(selected)
        today = QDate.currentDate()
        colors = self._bundle.calendar_colors
        scale = self._bundle.scale_factor
        gutter = max(24, round(28 * scale))
        width = max(1, self.width() - gutter)
        column_width = width / 7
        header_height = min(78, max(58, round(self.height() * 0.18)))
        body_top = header_height + _ALL_DAY_HEIGHT
        body_bottom = self.height() - 2
        body_height = max(1, body_bottom - body_top)
        if hasattr(self._schedule_manager, "schedules_between"):
            grouped = self._schedule_manager.schedules_between(
                start.toPyDate(), start.addDays(6).toPyDate()
            )
            day_schedules = [
                grouped.get(start.addDays(index).toString(QT_DATE_FORMAT), []) for index in range(7)
            ]
        else:
            day_schedules = [self._schedules_for(start.addDays(index)) for index in range(7)]
        has_all_day = any(
            not schedule.time for schedules in day_schedules for schedule in schedules
        )

        for index in range(7):
            current = start.addDays(index)
            rect = QRectF(
                gutter + index * column_width + 1,
                2,
                max(1, column_width - 2),
                self.height() - 4,
            )
            is_today = current == today
            is_selected = current == selected
            if not self._transparent_background:
                if not draw_wallpaper(
                    painter,
                    rect,
                    QSizeF(self.size()),
                    self._wallpaper,
                    QColor(colors["normal_cell_bg"]),
                    self._wallpaper_overlay,
                    radius=8,
                ):
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(colors["normal_cell_bg"]))
                    painter.drawRoundedRect(rect, 8, 8)

            if is_today or is_selected:
                band_key = "today_bg" if is_today else "select_bg"
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(colors[band_key]))
                painter.drawRoundedRect(
                    QRectF(rect.left(), rect.top(), rect.width(), header_height), 8, 8
                )

            cell = self._calendar.cell_data_for(current)
            header_color = colors[
                "today_text_color"
                if is_today
                else "select_text_color"
                if is_selected
                else "calendar_header_text"
            ]
            painter.setPen(QColor(header_color))
            painter.setFont(self._font(9, bold=True))
            painter.drawText(
                QRectF(rect.left(), rect.top() + 4, rect.width(), 14),
                Qt.AlignmentFlag.AlignHCenter,
                _WEEKDAY_NAMES[index],
            )
            painter.setFont(self._font(13, bold=True))
            painter.drawText(
                QRectF(rect.left(), rect.top() + 18, rect.width(), 20),
                Qt.AlignmentFlag.AlignHCenter,
                str(current.day()),
            )
            lunar_color = (
                header_color
                if (is_today or is_selected)
                else (colors["festival_red"] if cell.is_legal_hol else colors["normal_lunar_color"])
            )
            painter.setPen(QColor(lunar_color))
            painter.setFont(self._font(8))
            painter.drawText(
                QRectF(rect.left() + 2, rect.top() + 39, rect.width() - 4, 12),
                Qt.AlignmentFlag.AlignHCenter,
                cell.lunar_text,
            )
            mood_getter = getattr(self._calendar, "mood_for", None)
            mood = mood_getter(current) if callable(mood_getter) else ""
            emoji = MOOD_EMOJI.get(mood)
            if emoji:
                painter.setFont(self._font(9))
                painter.drawText(
                    QRectF(rect.right() - 18, rect.top() + 2, 16, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    emoji,
                )

        # 时间轴：6:00–24:00，每小时一条淡线，每两小时标一次时间
        line_color = QColor(self._bundle.resolver.color("border_color"))
        line_color.setAlpha(80)
        muted = QColor(self._bundle.resolver.color("normal_lunar_color"))
        painter.setFont(self._font(7))
        for hour in range(6, 25):
            y = (
                body_top
                + (hour * 60 - _TIME_START_MIN) / (_TIME_END_MIN - _TIME_START_MIN) * body_height
            )
            painter.setPen(QPen(line_color, 1))
            painter.drawLine(QPointF(gutter, y), QPointF(self.width() - 3, y))
            if hour % 2 == 0:
                painter.setPen(muted)
                painter.drawText(
                    QRectF(2, y - 8, gutter - 5, 16),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    f"{hour:02d}",
                )

        # 全天行
        painter.setPen(muted)
        painter.setFont(self._font(7))
        if has_all_day:
            painter.drawText(
                QRectF(2, header_height, gutter - 5, _ALL_DAY_HEIGHT),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "全天",
            )
        for index, schedules in enumerate(day_schedules):
            all_day = [schedule for schedule in schedules if not schedule.time]
            if not all_day:
                continue
            x = gutter + index * column_width + 3
            block = QRectF(x, header_height + 2, max(1, column_width - 6), _ALL_DAY_HEIGHT - 4)
            color = QColor(all_day[0].color or _SCHEDULE_DEFAULT)
            if not color.isValid():
                color = QColor(_SCHEDULE_DEFAULT)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(block, 3, 3)
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(self._font(7, bold=True))
            label = all_day[0].title
            if len(all_day) > 1:
                label += f" +{len(all_day) - 1}"
            painter.drawText(
                block.adjusted(3, 0, -2, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                painter.fontMetrics().elidedText(
                    label, Qt.TextElideMode.ElideRight, max(0, int(block.width() - 5))
                ),
            )

        # 定时日程块：按重叠关系分列，避免互相覆盖
        self._block_hits = []
        for index, schedules in enumerate(day_schedules):
            timed = []
            for schedule in schedules:
                if not schedule.time:
                    continue
                try:
                    hour, minute = (int(part) for part in schedule.time.split(":", 1))
                except (ValueError, AttributeError):
                    continue
                start_minutes = max(_TIME_START_MIN, min(_TIME_END_MIN - 15, hour * 60 + minute))
                duration = max(15, min(24 * 60, int(getattr(schedule, "duration_minutes", 60))))
                timed.append((start_minutes, duration, schedule))
            if not timed:
                continue
            timed.sort(key=lambda item: (item[0], -item[1]))

            groups = []
            current = []
            group_end = -1
            for item in timed:
                start_minutes = item[0]
                if current and start_minutes >= group_end:
                    groups.append(current)
                    current = []
                    group_end = -1
                current.append(item)
                group_end = max(group_end, start_minutes + item[1])
            if current:
                groups.append(current)

            base_x = gutter + index * column_width + 3
            for group in groups:
                lane_ends: list[int] = []
                lane_of: list[int] = []
                for start_minutes, duration, _schedule in group:
                    for lane, end in enumerate(lane_ends):
                        if start_minutes >= end:
                            lane_of.append(lane)
                            lane_ends[lane] = start_minutes + duration
                            break
                    else:
                        lane_of.append(len(lane_ends))
                        lane_ends.append(start_minutes + duration)
                lane_count = max(1, len(lane_ends))
                lane_width = max(4.0, (column_width - 6) / lane_count)
                for (start_minutes, duration, schedule), lane in zip(group, lane_of, strict=True):
                    y = (
                        body_top
                        + (start_minutes - _TIME_START_MIN)
                        / (_TIME_END_MIN - _TIME_START_MIN)
                        * body_height
                    )
                    height = max(
                        12.0,
                        duration / (_TIME_END_MIN - _TIME_START_MIN) * body_height,
                    )
                    height = min(height, max(4, body_bottom - y))
                    block = QRectF(
                        base_x + lane * lane_width,
                        y + 1,
                        max(4.0, lane_width - 2),
                        height - 1,
                    )
                    self._block_hits.append((block, schedule, week_start(selected).addDays(index)))
                    if (
                        self._drag_mode in ("move", "resize")
                        and self._drag_schedule is not None
                        and getattr(schedule, "id", None)
                        == getattr(self._drag_schedule, "id", None)
                    ):
                        continue
                    color = QColor(schedule.color or _SCHEDULE_DEFAULT)
                    if not color.isValid():
                        color = QColor(_SCHEDULE_DEFAULT)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(color)
                    painter.drawRoundedRect(block, 3, 3)
                    if block.width() >= 34:
                        painter.setPen(QColor("#FFFFFF"))
                        painter.setFont(self._font(7, bold=True))
                        painter.drawText(
                            block.adjusted(2, 1, -2, 0),
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                            schedule.time,
                        )
                    if height >= 28 and block.width() >= 44:
                        painter.setFont(self._font(7))
                        painter.drawText(
                            block.adjusted(2, 12, -2, -1),
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                            painter.fontMetrics().elidedText(
                                schedule.title,
                                Qt.TextElideMode.ElideRight,
                                max(0, int(block.width() - 4)),
                            ),
                        )

        # 拖拽预览
        self._preview_rect = None
        if self._drag_mode is not None and self._drag_date is not None:
            index = week_start(selected).daysTo(self._drag_date)
            if 0 <= index <= 6:
                preview_start = max(_TIME_START_MIN, min(_TIME_END_MIN - 15, self._drag_start))
                duration = max(15, min(24 * 60, self._drag_duration))
                y = (
                    body_top
                    + (preview_start - _TIME_START_MIN)
                    / (_TIME_END_MIN - _TIME_START_MIN)
                    * body_height
                )
                height = max(
                    12.0,
                    duration / (_TIME_END_MIN - _TIME_START_MIN) * body_height,
                )
                height = min(height, max(4, body_bottom - y))
                block = QRectF(
                    gutter + index * column_width + 3,
                    y + 1,
                    max(4, column_width - 6),
                    height - 1,
                )
                color = QColor(colors["today_bg"])
                conflict_getter = getattr(self._schedule_manager, "conflicts", None)
                if callable(conflict_getter):
                    preview_time = self._time_text(preview_start)
                    exclude_id = (
                        getattr(self._drag_schedule, "id", None)
                        if self._drag_mode in ("move", "resize")
                        else None
                    )
                    conflicts = conflict_getter(
                        self._drag_date.toPyDate(),
                        preview_time,
                        duration,
                        exclude_id=exclude_id,
                    )
                    if conflicts:
                        color = QColor(colors["festival_red"])
                color.setAlpha(60)
                painter.setBrush(color)
                painter.setPen(QPen(QColor(colors["today_bg"]), 1, Qt.PenStyle.DashLine))
                painter.drawRoundedRect(block, 4, 4)
                self._preview_rect = block

        # 当前时间线
        if 0 <= start.daysTo(today) <= 6:
            now = QTime.currentTime()
            now_minutes = now.hour() * 60 + now.minute()
            if _TIME_START_MIN <= now_minutes <= _TIME_END_MIN:
                y = (
                    body_top
                    + (now_minutes - _TIME_START_MIN)
                    / (_TIME_END_MIN - _TIME_START_MIN)
                    * body_height
                )
                index = start.daysTo(today)
                x = gutter + index * column_width
                painter.setPen(QPen(QColor(colors["festival_red"]), 1))
                painter.drawLine(QPointF(x + 2, y), QPointF(x + column_width - 2, y))
                painter.setBrush(QColor(colors["festival_red"]))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QPointF(x + 2, y), 2.5, 2.5)

    def _x_to_index(self, x: float) -> int:
        gutter = max(24, round(28 * self._bundle.scale_factor))
        width = max(1, self.width() - gutter)
        if x < gutter:
            return 0
        return min(6, max(0, int((x - gutter) * 7 / width)))

    def _body_geometry(self):
        gutter = max(24, round(28 * self._bundle.scale_factor))
        column_width = max(1, self.width() - gutter) / 7
        header_height = min(78, max(58, round(self.height() * 0.18)))
        body_top = header_height + _ALL_DAY_HEIGHT
        body_bottom = self.height() - 2
        body_height = max(1, body_bottom - body_top)
        return gutter, column_width, body_top, body_bottom, body_height

    def _show_quick_create(self, day_iso: str, time_text: str, duration: int) -> None:
        self._quick_date = day_iso
        self._quick_time = time_text
        self._quick_duration = duration
        target = QDate.fromString(day_iso, QT_DATE_FORMAT)
        gutter, column_width, body_top, body_bottom, body_height = self._body_geometry()
        index = week_start(self._calendar.selectedDate()).daysTo(target)
        start_minutes = self._minutes_from_text(time_text)
        y = (
            body_top
            + (start_minutes - _TIME_START_MIN) / (_TIME_END_MIN - _TIME_START_MIN) * body_height
        )
        width = min(
            max(150, round(column_width * 2.8)),
            max(80, self.width() - 8),
        )
        x = gutter + max(0, min(6, index)) * column_width + 2
        if x + width > self.width() - 4:
            x = max(4, self.width() - width - 4)
        if y + 28 > body_bottom:
            y = max(body_top, body_bottom - 30)
        self._editor.setGeometry(round(x), round(y), round(width), 26)
        self._editor.clear()
        self._editor.show()
        self._editor.raise_()
        self._editor.setFocus()

    def _commit_quick_create(self) -> None:
        title = self._editor.text().strip()
        if title and self._quick_date:
            self.schedule_created.emit(
                self._quick_date,
                self._quick_time,
                self._quick_duration,
                title,
            )
        self._cancel_quick_create()

    def _cancel_quick_create(self) -> None:
        if self._editor.isVisible():
            self._editor.hide()
        self._quick_date = ""
        self._quick_time = ""
        self._quick_duration = 30

    def _minutes_at(self, y: float) -> int:
        _, _, body_top, body_bottom, body_height = self._body_geometry()
        if y <= body_top:
            return _TIME_START_MIN
        if y >= body_bottom:
            return _TIME_END_MIN - 15
        raw = _TIME_START_MIN + (y - body_top) / body_height * (_TIME_END_MIN - _TIME_START_MIN)
        snapped = round(raw / 15) * 15
        return max(_TIME_START_MIN, min(_TIME_END_MIN - 15, snapped))

    @staticmethod
    def _time_text(minutes: int) -> str:
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    @staticmethod
    def _minutes_from_text(value: str) -> int:
        try:
            hour, minute = (int(part) for part in value.split(":", 1))
        except (ValueError, AttributeError):
            return _TIME_START_MIN
        return max(0, min(24 * 60 - 15, hour * 60 + minute))

    def mouseMoveEvent(self, event) -> None:
        if self.width() > 0:
            if self._drag_mode is not None:
                pos = event.position()
                if abs(pos.x() - self._drag_press_x) > 2 or abs(pos.y() - self._drag_press_y) > 2:
                    self._drag_moved = True
                if self._drag_mode == "create":
                    end = self._minutes_at(pos.y())
                    self._drag_start = min(self._drag_start, end)
                    self._drag_duration = max(15, abs(end - self._drag_start))
                elif self._drag_mode == "move":
                    index = self._x_to_index(pos.x())
                    self._drag_date = week_start(self._calendar.selectedDate()).addDays(index)
                    start = self._minutes_at(pos.y()) - self._drag_offset
                    self._drag_start = max(
                        _TIME_START_MIN,
                        min(_TIME_END_MIN - self._drag_duration, start),
                    )
                elif self._drag_mode == "resize":
                    self._drag_duration = max(
                        15,
                        min(
                            24 * 60,
                            self._minutes_at(pos.y()) - self._drag_start,
                        ),
                    )
                self.update()
                event.accept()
                return
            index = self._x_to_index(event.position().x())
            current = week_start(self._calendar.selectedDate()).addDays(index)
            self.setToolTip(self._tooltip_for(current))
            pos = event.position()
            hit = next(
                (entry for entry in reversed(self._block_hits) if entry[0].contains(pos)),
                None,
            )
            if hit is not None:
                near_bottom = pos.y() >= hit[0].bottom() - 5
                self.setCursor(
                    Qt.CursorShape.SizeVerCursor if near_bottom else Qt.CursorShape.SizeAllCursor
                )
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, _event) -> None:
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        super().leaveEvent(_event)

    def hideEvent(self, event) -> None:
        self._cancel_quick_create()
        super().hideEvent(event)

    def _tooltip_for(self, current: QDate) -> str:
        label = current.toString(QT_DATE_FORMAT)
        schedules = self._schedules_for(current)
        details = (
            [tr("calendar.no_schedule")]
            if not schedules
            else [
                f"{item.time or '全天'}  {item.title}"
                + (f"（{getattr(item, 'duration_minutes', 60)} 分钟）" if item.time else "")
                for item in schedules
            ]
        )
        free_time_getter = getattr(self._schedule_manager, "free_time_slots", None)
        free_slots = free_time_getter(current.toPyDate()) if callable(free_time_getter) else []
        if free_slots:
            details.append(
                "空闲（至少30分钟）："
                + "、".join(f"{start}-{end}" for start, end in free_slots[:3])
            )
        return f"{label}\n" + "\n".join(details)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            if self._editor.isVisible():
                self._cancel_quick_create()
            pos = event.position()
            index = self._x_to_index(pos.x())
            day = week_start(self._calendar.selectedDate()).addDays(index)
            self.date_selected.emit(day)
            _, _, body_top, _, _ = self._body_geometry()
            if pos.y() < body_top:
                event.accept()
                return
            hit = next(
                (entry for entry in reversed(self._block_hits) if entry[0].contains(pos)),
                None,
            )
            self._drag_moved = False
            self._drag_press_x = pos.x()
            self._drag_press_y = pos.y()
            if hit is not None:
                block, schedule, hit_day = hit
                self._drag_schedule = schedule
                self._drag_date = hit_day
                self._drag_start = self._minutes_from_text(schedule.time)
                self._drag_duration = max(15, int(getattr(schedule, "duration_minutes", 60)))
                self._drag_mode = "resize" if pos.y() >= block.bottom() - 5 else "move"
                self._drag_offset = (
                    0
                    if self._drag_mode == "resize"
                    else self._minutes_at(pos.y()) - self._drag_start
                )
            else:
                self._drag_schedule = None
                self._drag_date = day
                self._drag_start = self._minutes_at(pos.y())
                self._drag_duration = 30
                self._drag_mode = "create"
                self._drag_offset = 0
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            hit = next(
                (
                    entry
                    for entry in reversed(self._block_hits)
                    if entry[0].contains(event.position())
                ),
                None,
            )
            if hit is not None:
                schedule_id = getattr(hit[1], "id", "")
                if schedule_id:
                    self.schedule_edit_requested.emit(schedule_id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_mode is not None:
            if self._drag_moved:
                day_iso = self._drag_date.toString(QT_DATE_FORMAT)
                if self._drag_mode == "create":
                    self._show_quick_create(
                        day_iso, self._time_text(self._drag_start), self._drag_duration
                    )
                elif self._drag_schedule is not None:
                    self.schedule_moved.emit(
                        getattr(self._drag_schedule, "id", ""),
                        day_iso,
                        self._time_text(self._drag_start),
                        self._drag_duration,
                    )
            self._drag_mode = None
            self._drag_schedule = None
            self._drag_date = None
            self._drag_moved = False
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)
