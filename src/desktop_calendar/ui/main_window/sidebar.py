# coding: utf-8
"""快捷侧栏：显隐切换、宽度重算与入口按钮分发。"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRect
from PyQt6.QtWidgets import (
    QApplication,
)

from desktop_calendar.utils.logging_setup import APP_LOGGER_NAME

from .helpers import _screen_ui_scale

logger = logging.getLogger(APP_LOGGER_NAME)


class MainWindowSidebarMixin:
    """快捷侧栏：显隐切换、宽度重算与入口按钮分发。"""

    def _toggle_sidebar(self, visible: bool) -> None:
        closing_geometry = self.sidebar.geometry() if not visible else None
        self._sidebar_visible = visible
        self.btn_sidebar.setToolTip("关闭快捷侧边栏" if visible else "打开快捷侧边栏")
        screen = self.windowHandle().screen() if self.windowHandle() is not None else None
        if screen is None:
            screen = QApplication.screenAt(self.frameGeometry().center())
        # 抽屉覆盖在主窗体上，展开/收起不再改变窗口尺寸，也不重算 UI 缩放
        self.theme_mgr.set_ui_scale(_screen_ui_scale(screen))
        self._apply_theme_geometry(self.theme_mgr.current)
        self._refresh_styles(self.theme_mgr.current)
        # _apply_theme_geometry 会把信息栏重置为主题上限，这里按实际行数收回
        self._refresh_info_label()
        self._animate_sidebar(visible, closing_geometry=closing_geometry)
        if visible:
            self.important_days.refresh_if_new_day()
            self.sidebar_services_widget.refresh()
        if screen is not None:
            available = screen.availableGeometry()
            right = max(available.left(), available.right() - self.width() + 1)
            self.move(
                max(available.left(), min(self.x(), right)),
                max(available.top(), min(self.y(), available.bottom() - self.height() + 1)),
            )

    def _animate_sidebar(self, visible: bool, *, closing_geometry: QRect | None = None) -> None:
        """用短距离几何动画切换侧栏抽屉，不占用主布局空间。"""
        previous = getattr(self, "_sidebar_animation", None)
        if previous is not None:
            previous.stop()

        target = self.sidebar.geometry()
        if visible:
            self.sidebar.setVisible(True)
            self.sidebar.raise_()
            start = QRect(
                target.x() + max(24, round(target.width() * 0.18)),
                target.y(),
                target.width(),
                target.height(),
            )
            animation = QPropertyAnimation(self.sidebar, b"geometry", self)
            animation.setStartValue(start)
            animation.setEndValue(target)
        else:
            if closing_geometry is None or closing_geometry.width() <= 0:
                self.sidebar.hide()
                return
            offset = max(24, round(closing_geometry.width() * 0.18))
            start = QRect(closing_geometry)
            end = QRect(
                start.x() + offset,
                start.y(),
                start.width(),
                start.height(),
            )
            # Geometry setup collapses the closed sidebar to width 0; keep its
            # visible width until the closing animation finishes.
            self.sidebar.setFixedWidth(closing_geometry.width())
            self.sidebar.setGeometry(start)
            animation = QPropertyAnimation(self.sidebar, b"geometry", self)
            animation.setStartValue(start)
            animation.setEndValue(end)
            animation.finished.connect(self._finish_sidebar_close)
        animation.setDuration(180)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sidebar_animation = animation
        animation.start()

    def _finish_sidebar_close(self) -> None:
        if self._sidebar_visible:
            return
        self.sidebar.hide()
        self.sidebar.setFixedWidth(0)

    def _run_sidebar_action(self, action) -> None:
        if self._sidebar_visible:
            self.btn_sidebar.setChecked(False)
        action()
