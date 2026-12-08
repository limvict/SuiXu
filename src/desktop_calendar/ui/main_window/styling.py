# coding: utf-8
"""主题刷新：把 ThemeBundle 里的 QSS/字体/图标套到各控件上。"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QRectF, QSizeF, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QApplication,
)

from desktop_calendar.ui.calendar_wallpaper import draw_wallpaper, load_wallpaper
from desktop_calendar.ui.theme import ThemeBundle, qss
from desktop_calendar.utils.logging_setup import APP_LOGGER_NAME

logger = logging.getLogger(APP_LOGGER_NAME)


class MainWindowStylingMixin:
    """主题刷新：把 ThemeBundle 里的 QSS/字体/图标套到各控件上。"""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        pixmap = getattr(self, "_wallpaper_pixmap", None)
        if pixmap is None or pixmap.isNull():
            return
        bundle = self.theme_mgr.current
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_wallpaper(
            painter,
            QRectF(self.rect()),
            QSizeF(self.size()),
            pixmap,
            QColor(bundle.resolver.color("bg_main")),
            self._wallpaper_overlay,
            radius=bundle.resolver.int("corner_radius"),
        )
        painter.end()

    def _refresh_styles(self, b: ThemeBundle):
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(b.qss.tooltip)
        self.view_selector.setStyleSheet(b.qss.header_combo)
        wall = self._wallpaper_pixmap is not None
        if wall:
            self.content_widget.setStyleSheet(
                b.qss.content_widget_sidebar_wallpaper
                if self._sidebar_visible
                else b.qss.content_widget_wallpaper
            )
            self.sidebar.setStyleSheet(
                b.qss.sidebar_panel_wallpaper
                if self._sidebar_visible
                else b.qss.sidebar_panel_flat_wallpaper
            )
        else:
            self.content_widget.setStyleSheet(
                b.qss.content_widget_sidebar if self._sidebar_visible else b.qss.content_widget
            )
            self.sidebar.setStyleSheet(
                b.qss.sidebar_panel if self._sidebar_visible else b.qss.sidebar_panel_flat
            )
        self.btn_sidebar_close.setStyleSheet(b.qss.sidebar_close)
        # 侧边栏的滚动条也要套主题 QSS，否则会回落到系统原生滑块
        self.sidebar_scroll.setStyleSheet(qss.TRANSPARENT_SCROLL_AREA + b.qss.scrollbar)
        viewport = self.sidebar_scroll.viewport()
        viewport.setObjectName("sidebar_viewport")
        viewport.setStyleSheet(qss.transparent_widget("sidebar_viewport"))
        self.sidebar_content.setObjectName("sidebar_content")
        self.sidebar_content.setStyleSheet(qss.transparent_widget("sidebar_content"))
        self.weather_widget.apply_theme(b)
        self.important_days.apply_theme(b)
        self.daily_fortune_widget.apply_theme(b)
        self.sidebar_services_widget.apply_theme(b)
        self.cal.setStyleSheet(b.qss.calendar + (b.qss.calendar_wallpaper if wall else ""))
        if hasattr(self, "month_week_header"):
            self.month_week_header.setStyleSheet(b.qss.month_week_header)
        for btn in (self.btn_prev, self.btn_next, self.btn_mood, self.btn_sidebar):
            btn.setStyleSheet(b.qss.nav_buttons)
        for btn in (self.btn_minimize, self.btn_close):
            btn.setStyleSheet(b.qss.window_buttons)
        self.header_sep.setStyleSheet(b.qss.header_separator)
        for button in self._sidebar_buttons:
            button.setStyleSheet(b.qss.sidebar_action)
        # 打卡双按钮用居中样式，覆盖上面「常用」网格的左对齐样式
        for button in (self.btn_punch_in, self.btn_punch_out):
            button.setStyleSheet(b.qss.attendance_punch)
        self.btn_attendance_stats.setStyleSheet(b.qss.attendance_stats)
        self.attendance_summary_label.setStyleSheet(b.qss.sidebar_subtitle)
        self.sidebar_attendance_header.setStyleSheet(b.qss.sidebar_section_title)
        self.sidebar_attendance_title.setStyleSheet(b.qss.sidebar_section_title)
        self.sidebar_focus_header.setStyleSheet(b.qss.sidebar_section_title)
        self.sidebar_focus_title.setStyleSheet(b.qss.sidebar_section_title)
        for label in (self.attendance_status_label, self.focus_status_label):
            label.setStyleSheet(b.qss.sidebar_status)
        self.sidebar_title.setStyleSheet(b.qss.sidebar_title)
        self.sidebar_subtitle.setStyleSheet(b.qss.sidebar_subtitle)
        self._sidebar_settings_hint.setStyleSheet(b.qss.sidebar_subtitle)
        self.sidebar_footer.setStyleSheet(
            f"QWidget#sidebar_footer {{ background: transparent;"
            f" border-top: 1px solid {b.resolver.color('border_color')}; }}"
        )
        self.btn_today.setStyleSheet(b.qss.today_button)
        self.cal_title.setStyleSheet(b.qss.cal_title)
        self.info_label.setStyleSheet(b.qss.info_label)

    def apply_theme(self, bundle):
        steps = (
            ("setFont", lambda: self.setFont(bundle.fonts.global_)),
            ("window_icon", lambda: self._apply_window_icon(bundle)),
            ("layout_metrics", lambda: self._apply_layout_metrics(bundle)),
            ("geometry", lambda: self._apply_theme_geometry(bundle)),
            ("styles", lambda: self._refresh_styles(bundle)),
            ("row_heights", self._sync_row_heights),
            ("calendar", lambda: self.cal.apply_theme(bundle)),
            ("calendar_views", lambda: self._apply_overview_themes(bundle)),
            ("title", self.update_calendar_title),
            ("tray", lambda: self.tray_mgr.update_theme(bundle)),
            ("info", lambda: self._refresh_info_label(bundle.resolver)),
            ("repaint", self.update),
        )
        failed = []
        for step_name, fn in steps:
            try:
                fn()
            except Exception:
                failed.append(step_name)
                logger.exception("主题应用步骤 %s 失败 bundle=%s", step_name, bundle.name)
        if failed:
            logger.warning("主题 %s 部分步骤失败: %s", bundle.name, ",".join(failed))
        else:
            logger.info("主题已应用: %s", bundle.name)

    def set_calendar_wallpaper(
        self,
        path: str,
        overlay_percent: int,
    ) -> None:
        """兼容单张壁纸入口。"""
        self.set_calendar_wallpapers([path] if path else [], overlay_percent, loop=False)

    def set_calendar_wallpapers(
        self,
        paths,
        overlay_percent: int,
        *,
        loop: bool = True,
        interval_min: int = 30,
    ) -> None:
        """整窗壁纸入口：多张图片按间隔循环播放。"""
        if not hasattr(self, "_wallpaper_timer"):
            self._wallpaper_timer = QTimer(self)
            self._wallpaper_timer.timeout.connect(self._next_wallpaper)
        self._wallpaper_timer.stop()
        cleaned = []
        for path in paths if isinstance(paths, (list, tuple)) else []:
            if isinstance(path, str) and path and path not in cleaned:
                cleaned.append(path)
        self._wallpaper_paths = cleaned
        self._wallpaper_index = 0
        self._wallpaper_loop = bool(loop)
        self._wallpaper_interval_min = max(5, min(240, int(interval_min)))
        self._wallpaper_overlay = max(20, min(90, int(overlay_percent)))

        pixmap = None
        while cleaned and pixmap is None:
            path = cleaned[self._wallpaper_index]
            pixmap = load_wallpaper(path)
            if pixmap is None:
                logger.warning("无法读取窗口壁纸: %s", path)
                self._wallpaper_index = (self._wallpaper_index + 1) % len(cleaned)
                if self._wallpaper_index == 0:
                    cleaned = []
        self._apply_wallpaper_pixmap(pixmap)
        if pixmap is not None and self._wallpaper_loop and len(cleaned) > 1:
            self._wallpaper_timer.start(self._wallpaper_interval_min * 60_000)

    def _next_wallpaper(self) -> None:
        paths = getattr(self, "_wallpaper_paths", [])
        if len(paths) < 2:
            self._wallpaper_timer.stop()
            return
        for _ in range(len(paths)):
            self._wallpaper_index = (self._wallpaper_index + 1) % len(paths)
            pixmap = load_wallpaper(paths[self._wallpaper_index])
            if pixmap is not None:
                self._apply_wallpaper_pixmap(pixmap)
                break
        else:
            self._wallpaper_timer.stop()

    def _apply_wallpaper_pixmap(self, pixmap) -> None:
        was_active = self._wallpaper_pixmap is not None
        self._wallpaper_pixmap = pixmap
        transparent = pixmap is not None
        if was_active != transparent:
            # 壁纸由主窗口统一绘制；三个日历视图不再各自铺底图，避免接缝错位
            for view in (self.cal, self.week_view, self.year_view):
                view.set_transparent_background(transparent)
                view.set_wallpaper(None, self._wallpaper_overlay)
            # 构建早期侧栏卡片还没创建，等 _finish_layout 的统一刷新
            if hasattr(self, "sidebar_services_widget"):
                self._refresh_styles(self.theme_mgr.current)
        self.update()

    def _apply_overview_themes(self, bundle) -> None:
        self.week_view.apply_theme(bundle)
        self.year_view.apply_theme(bundle)
