# coding: utf-8
"""控件搭建：窗口外壳、侧栏与日历布局、快捷键、尺寸与阴影。"""

from __future__ import annotations

import logging

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_calendar.config.constants import DEFAULT_THEME
from desktop_calendar.config.i18n import tr
from desktop_calendar.config.manager import config
from desktop_calendar.infrastructure.platform import dwm
from desktop_calendar.ui.calendar_views import (
    CalendarWeekView,
    CalendarYearView,
)
from desktop_calendar.ui.calendar_widget import LunarCalendarWidget
from desktop_calendar.ui.controllers import settings_controller
from desktop_calendar.ui.dialogs import (
    msg_error,
)
from desktop_calendar.ui.icon_manager import IconManager
from desktop_calendar.ui.panel import SchedulePanel
from desktop_calendar.ui.theme import ThemeBundle, qss
from desktop_calendar.ui.theme.bundle import LAYOUT
from desktop_calendar.ui.widgets import (
    DailyFortuneWidget,
    ImportantDaysWidget,
    SidebarServicesWidget,
    WeatherWidget,
)
from desktop_calendar.utils.logging_setup import APP_LOGGER_NAME

logger = logging.getLogger(APP_LOGGER_NAME)


class MainWindowLayoutMixin:
    """控件搭建：窗口外壳、侧栏与日历布局、快捷键、尺寸与阴影。"""

    def _setup_window(self):
        b = self.theme_mgr.current
        self.resize(DEFAULT_THEME["window_width"], DEFAULT_THEME["window_height"])
        flags = (
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setObjectName("MainWindow")
        self.setStyleSheet(qss.WINDOW_SHELL)
        bg = QColor(b.theme.get("bg_main", "#ffffff"))
        is_dark = bg.isValid() and bg.lightness() < 128
        dwm.apply_dwm_fix(self, dark_mode=is_dark)
        self.setFont(b.fonts.global_)

        self._apply_window_icon(b)

    def _apply_window_icon(self, bundle: ThemeBundle) -> None:
        # 1. 获取当前主题对应的图标
        icon = IconManager.get_app_icon(bundle)

        # 2. 设置给主窗口（影响窗口左上角）
        self.setWindowIcon(icon)

        # 3. 设置给 QApplication（影响任务栏、Alt+Tab、弹窗）
        IconManager.apply_global_icon(bundle)

    def build_ui(self):
        b = self.theme_mgr.current
        self._build_shell()

        self._build_top_bar(b)
        self._build_calendar_panel(b)

        self._build_sidebar_cards()
        self._finish_layout(b)

    def _build_shell(self) -> None:
        """窗口骨架：根布局、内容区、侧栏容器与标题行。"""
        self._root_layout = QHBoxLayout(self)
        self._root_layout.setSpacing(0)

        self.content_widget = QWidget()
        self.content_widget.setObjectName("content_widget")
        self.sidebar = QWidget(self)
        self.sidebar.setObjectName("quick_sidebar")
        self._sidebar_shadow = QGraphicsDropShadowEffect(self.sidebar)
        self._sidebar_shadow.setBlurRadius(24)
        self._sidebar_shadow.setOffset(-4, 0)
        self._sidebar_shadow.setColor(QColor(0, 0, 0, 55))
        self.sidebar.setGraphicsEffect(self._sidebar_shadow)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        self.sidebar_scroll = QScrollArea(self.sidebar)
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_content = QWidget()
        self._sidebar_layout = QVBoxLayout(self.sidebar_content)
        self.sidebar_scroll.setWidget(self.sidebar_content)
        sidebar_layout.addWidget(self.sidebar_scroll)
        self.sidebar_footer = QWidget(self.sidebar)
        self.sidebar_footer.setObjectName("sidebar_footer")
        self.sidebar_footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._sidebar_footer_layout = QVBoxLayout(self.sidebar_footer)
        self._sidebar_footer_layout.setContentsMargins(16, 8, 16, 14)
        self._sidebar_footer_layout.setSpacing(6)
        sidebar_layout.addWidget(self.sidebar_footer)
        self.sidebar_title = QLabel("岁序")
        self.sidebar_title.setObjectName("sidebar_title")
        self.sidebar_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sidebar_subtitle = QLabel("快捷中心 · 日历 · 日程")
        self.sidebar_subtitle.setObjectName("sidebar_subtitle")
        self.btn_sidebar_close = QPushButton("×", self.sidebar)
        self.btn_sidebar_close.setObjectName("sidebar_close")
        self.btn_sidebar_close.setToolTip("关闭侧边栏")
        self.btn_sidebar_close.clicked.connect(lambda: self.btn_sidebar.setChecked(False))
        sidebar_heading = QVBoxLayout()
        self._sidebar_heading_layout = sidebar_heading
        sidebar_heading.setContentsMargins(0, 0, 0, 0)
        sidebar_heading.setSpacing(LAYOUT["sidebar_heading_spacing"])
        sidebar_heading.addWidget(self.sidebar_title)
        sidebar_heading.addWidget(self.sidebar_subtitle)
        sidebar_header = QHBoxLayout()
        self._sidebar_header_layout = sidebar_header
        sidebar_header.setContentsMargins(0, 0, 0, 0)
        sidebar_header.setSpacing(LAYOUT["sidebar_header_spacing"])
        sidebar_header.addLayout(sidebar_heading, stretch=1)
        sidebar_header.addWidget(self.btn_sidebar_close)
        self.sidebar_attendance_header = QWidget(self.sidebar)
        self.sidebar_attendance_header.setObjectName("sidebar_attendance_header")
        attendance_header_layout = QHBoxLayout(self.sidebar_attendance_header)
        attendance_header_layout.setContentsMargins(0, 0, 0, 0)
        attendance_header_layout.setSpacing(0)
        self.sidebar_attendance_title = QLabel("今日状态", self.sidebar_attendance_header)
        self.sidebar_attendance_title.setObjectName("sidebar_section_title")
        self.sidebar_attendance_title.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        attendance_header_layout.addWidget(self.sidebar_attendance_title, stretch=1)
        self.attendance_status_label = QLabel()
        self.attendance_status_label.setObjectName("attendance_status")
        self.attendance_status_label.setWordWrap(True)

        # 「专注」与「今日状态」共用同一套区块标题样式
        self.sidebar_focus_header = QWidget(self.sidebar)
        self.sidebar_focus_header.setObjectName("sidebar_focus_header")
        focus_header_layout = QHBoxLayout(self.sidebar_focus_header)
        focus_header_layout.setContentsMargins(0, 0, 0, 0)
        focus_header_layout.setSpacing(0)
        self.sidebar_focus_title = QLabel(tr("sidebar.focus_title"), self.sidebar_focus_header)
        self.sidebar_focus_title.setObjectName("sidebar_section_title")
        self.sidebar_focus_title.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        focus_header_layout.addWidget(self.sidebar_focus_title, stretch=1)
        self.focus_status_label = QLabel()
        self.focus_status_label.setObjectName("focus_status")
        self.focus_status_label.setWordWrap(True)
        self._sidebar_layout.addLayout(sidebar_header)

        self._content_layout = QVBoxLayout(self.content_widget)
        self._content_layout.setContentsMargins(
            LAYOUT["margin"], LAYOUT["margin"], LAYOUT["margin"], LAYOUT["margin"]
        )
        self._content_layout.setSpacing(LAYOUT["section_spacing"])

        self.calendar_container = QWidget()
        self._calendar_layout = QVBoxLayout(self.calendar_container)
        self._calendar_layout.setContentsMargins(0, 0, 0, 0)
        self._calendar_layout.setSpacing(LAYOUT["section_spacing"])

    def _build_top_bar(self, b) -> None:
        """顶部栏：月份导航、年月标题、视图选择与窗口按钮。"""
        top_bar = QWidget()
        top_layout = QHBoxLayout(top_bar)
        self._top_layout = top_layout
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(LAYOUT["row_spacing"])
        self.btn_prev = QPushButton("<")
        self.btn_prev.setFixedWidth(b.window.nav_btn_width)
        self.btn_prev.setToolTip("上个月（PageUp）")
        self.btn_prev.setAccessibleName("上个月")
        self.btn_prev.clicked.connect(self.prev_month)
        # 标题同时是年月跳转入口（点了弹年月选择），比纯文字更容易被发现
        self.cal_title = QPushButton("")
        self.cal_title.setObjectName("cal_title")
        self.cal_title.setFlat(True)
        self.cal_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cal_title.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cal_title.setToolTip("点击跳转到指定年月")
        self.cal_title.setAccessibleName("当前年月")
        self.cal_title.clicked.connect(self._open_month_picker)
        self.btn_next = QPushButton(">")
        self.btn_next.setFixedWidth(b.window.nav_btn_width)
        self.btn_next.setToolTip("下个月（PageDown）")
        self.btn_next.setAccessibleName("下个月")
        self.btn_next.clicked.connect(self.next_month)
        self.view_selector = QComboBox()
        self.view_selector.addItem("月", "month")
        self.view_selector.addItem("周", "week")
        self.view_selector.addItem("年", "year")
        self.view_selector.setFixedWidth(b.layout.view_selector_width)
        self.view_selector.setToolTip("切换日历视图")
        self.view_selector.setAccessibleName("日历视图")
        self.view_selector.currentIndexChanged.connect(
            lambda _index: self.set_calendar_view(self.view_selector.currentData())
        )
        top_layout.addWidget(self.btn_prev)
        top_layout.addWidget(self.cal_title, stretch=1)
        top_layout.addWidget(self.btn_next)
        top_layout.addWidget(self.view_selector)
        self.btn_sidebar = QPushButton("☰")
        self.btn_sidebar.setCheckable(True)
        self.btn_sidebar.setFixedWidth(b.window.nav_btn_width)
        self.btn_sidebar.setToolTip("打开快捷侧边栏")
        self.btn_sidebar.setAccessibleName("快捷侧边栏")
        self.btn_sidebar.toggled.connect(self._toggle_sidebar)
        top_layout.addWidget(self.btn_sidebar)

        # 细分隔线：左边是内容相关控件，右边是窗口控制
        self.header_sep = QFrame()
        self.header_sep.setObjectName("header_sep")
        self.header_sep.setFixedWidth(1)
        top_layout.addWidget(self.header_sep)

        # 无边框窗口没有系统标题栏，这里补两个窗口按钮：
        # 最小化 = 收进任务栏；关闭 = 收进托盘（程序继续后台运行）
        win_btn_width = b.layout.window_button_width
        self.btn_minimize = QPushButton("—")
        self.btn_minimize.setObjectName("win_minimize")
        self.btn_minimize.setFixedWidth(win_btn_width)
        self.btn_minimize.setToolTip("最小化到任务栏")
        self.btn_minimize.setAccessibleName("最小化")
        self.btn_minimize.clicked.connect(self._hide_or_minimize)
        top_layout.addWidget(self.btn_minimize)

        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("win_close")
        self.btn_close.setFixedWidth(win_btn_width)
        if self.tray_mgr.available:
            self.btn_close.setToolTip("关闭到托盘（程序继续后台运行）")
        else:
            self.btn_close.setToolTip("退出程序")
        self.btn_close.setAccessibleName("关闭")
        self.btn_close.clicked.connect(self.close)
        top_layout.addWidget(self.btn_close)
        self._calendar_layout.addWidget(top_bar)

    def _build_calendar_panel(self, b) -> None:
        """日历区：月/周/年视图、壁纸、日程面板、信息栏与操作行。"""
        self.calendar = LunarCalendarWidget(self, b, config.get("important_days", []))
        self.cal = self.calendar
        self.cal.currentPageChanged.connect(self.update_calendar_title)
        self.cal.currentPageChanged.connect(self._refresh_schedule_markers)
        self.cal.currentPageChanged.connect(lambda *_args: self._update_mood_button())
        self.cal.selectionChanged.connect(self.on_calendar_select_changed)
        self.cal.setGridVisible(False)
        self.cal.setNavigationBarVisible(False)
        self.cal.setVerticalHeaderFormat(self.cal.VerticalHeaderFormat.NoVerticalHeader)
        # QCalendarWidget 自带的星期表头会画一块不透明白底；关掉后由下面的
        # 透明标签行顶替，整窗壁纸才能连续。
        self.cal.setHorizontalHeaderFormat(self.cal.HorizontalHeaderFormat.NoHorizontalHeader)
        self.month_week_header = QWidget(self.calendar_container)
        self.month_week_header.setObjectName("month_week_header")
        week_layout = QHBoxLayout(self.month_week_header)
        week_layout.setContentsMargins(0, 0, 0, 0)
        week_layout.setSpacing(0)
        self.month_week_labels = []
        for index, name in enumerate(("一", "二", "三", "四", "五", "六", "日")):
            label = QLabel(f"周{name}", self.month_week_header)
            label.setObjectName("month_weekday")
            label.setProperty("weekend", index >= 5)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            week_layout.addWidget(label, 1)
            self.month_week_labels.append(label)
        self._calendar_layout.addWidget(self.month_week_header)
        self.calendar_views = QStackedWidget(self.calendar_container)
        self.calendar_views.addWidget(self.cal)
        self.week_view = CalendarWeekView(self.cal, self._schedule_mgr, b, self.calendar_views)
        self.week_view.date_selected.connect(self._select_week_date)
        self.week_view.schedule_created.connect(self._create_schedule_from_timeline)
        self.week_view.schedule_moved.connect(self._move_schedule_from_timeline)
        self.week_view.schedule_edit_requested.connect(self._open_schedule_dialog_for)
        self.calendar_views.addWidget(self.week_view)
        self.year_view = CalendarYearView(self.cal, b, self.calendar_views)
        self.year_view.date_selected.connect(self._select_year_date)
        self.year_view.month_selected.connect(self._select_year_month)
        self.calendar_views.addWidget(self.year_view)
        wallpaper_paths = config.get("calendar_wallpapers", []) or []
        if not wallpaper_paths:
            single_wallpaper = config.get("calendar_wallpaper", "")
            wallpaper_paths = [single_wallpaper] if single_wallpaper else []
        self.set_calendar_wallpapers(
            wallpaper_paths,
            config.get("calendar_wallpaper_overlay", 58),
            loop=config.get("calendar_wallpaper_loop", True),
            interval_min=config.get("calendar_wallpaper_interval_min", 30),
        )
        self._calendar_layout.addWidget(self.calendar_views, stretch=1)

        self.schedule_panel = SchedulePanel(self._schedule_mgr, self.calendar_container)
        self.schedule_panel.manage_requested.connect(self._open_schedule_dialog)
        self.schedule_panel.quick_add_requested.connect(self._quick_add_schedule)
        self.schedule_panel.focus_requested.connect(self._start_focus_for_schedule)
        self.schedule_panel.changed.connect(self._refresh_schedule_ui)
        self.schedule_panel.save_failed.connect(
            lambda error: msg_error(self, tr("msg.error"), f"无法更新日程：{error}")
        )
        self._calendar_layout.addWidget(self.schedule_panel)
        info_row = QHBoxLayout()
        self._info_row = info_row
        info_row.setSpacing(LAYOUT["row_spacing"])
        info_row.setContentsMargins(0, 0, 0, 0)

        self.info_label = QLabel()
        self.info_label.setObjectName("info_label")
        font = self.info_label.font()
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.info_label.setFont(font)
        self.info_label.setFixedHeight(b.window.info_label_height)
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.info_label.setWordWrap(True)
        info_row.addWidget(self.info_label, stretch=1)
        action_row = QHBoxLayout()
        self._action_row = action_row
        action_row.setSpacing(LAYOUT["row_spacing"])
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.addStretch(1)
        self.btn_mood = QPushButton(tr("btn.mood"))
        self.btn_mood.clicked.connect(self._open_mood_dialog)
        action_row.addWidget(self.btn_mood, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.btn_today = QPushButton(tr("btn.today"))
        self.btn_today.setObjectName("today_btn")
        self.btn_today.clicked.connect(self.goto_today)
        action_row.addWidget(self.btn_today, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._calendar_layout.addLayout(info_row)
        self._calendar_layout.addLayout(action_row)
        self._content_layout.addWidget(self.calendar_container, stretch=1)

    def _build_sidebar_cards(self) -> None:
        """侧栏内容：天气、重要日子、今日灵感、考勤与常用入口。"""
        self.weather_widget = WeatherWidget(self.weather_source, config, self.sidebar)
        self._sidebar_layout.addWidget(self.weather_widget)
        self.important_days = ImportantDaysWidget(config.get("important_days", []), self.sidebar)
        self.important_days.activated.connect(self._open_important_day_date)
        self.important_days.manage_requested.connect(
            lambda: settings_controller.open_important_days_manager(self)
        )
        self.important_days.add_requested.connect(
            lambda: settings_controller.add_important_day(self)
        )
        self._sidebar_layout.addWidget(self.important_days)
        # 今日灵感放在天气与重要日子之后，保持首屏核心信息优先。
        self.sidebar_services_widget = SidebarServicesWidget(
            self.sidebar_services_source, self.sidebar
        )
        self._sidebar_layout.addWidget(self.sidebar_services_widget)
        self._sidebar_layout.addWidget(self.sidebar_attendance_header)
        self._sidebar_layout.addWidget(self.attendance_status_label)

        # 上班 / 下班拆成两个按钮：各自独立可用状态，避免"下一步该点哪个"的猜测
        punch_row = QHBoxLayout()
        self._punch_row = punch_row
        punch_row.setContentsMargins(0, 0, 0, 0)
        punch_row.setSpacing(LAYOUT["row_spacing"])
        self.btn_punch_in = QPushButton(tr("attendance.punch_in"))
        self.btn_punch_in.setObjectName("attendance_punch")
        self.btn_punch_in.setAccessibleName(tr("attendance.punch_in"))
        self.btn_punch_in.clicked.connect(lambda: self._do_punch("in"))
        self.btn_punch_out = QPushButton(tr("attendance.punch_out"))
        self.btn_punch_out.setObjectName("attendance_punch")
        self.btn_punch_out.setAccessibleName(tr("attendance.punch_out"))
        self.btn_punch_out.clicked.connect(lambda: self._do_punch("out"))
        # 两个按钮等宽：Ignored 让布局忽略文本长度差异，按 stretch 均分
        for button in (self.btn_punch_in, self.btn_punch_out):
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        punch_row.addWidget(self.btn_punch_in, stretch=1)
        punch_row.addWidget(self.btn_punch_out, stretch=1)
        self._sidebar_layout.addLayout(punch_row)

        # 统计行：本周出勤摘要 + 「统计」入口（打开考勤统计对话框）
        stats_row = QHBoxLayout()
        self._stats_row = stats_row
        stats_row.setContentsMargins(0, 0, 0, 0)
        stats_row.setSpacing(LAYOUT["row_spacing"])
        self.attendance_summary_label = QLabel()
        self.attendance_summary_label.setObjectName("attendance_summary")
        self.btn_attendance_stats = QPushButton(tr("attendance.stats"))
        self.btn_attendance_stats.setObjectName("attendance_stats")
        self.btn_attendance_stats.setAccessibleName(tr("attendance.stats"))
        self.btn_attendance_stats.setFlat(True)
        self.btn_attendance_stats.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_attendance_stats.setToolTip(tr("attendance.stats_tip"))
        self.btn_attendance_stats.clicked.connect(lambda: self.open_attendance_dialog("week"))
        stats_row.addWidget(self.attendance_summary_label, stretch=1)
        stats_row.addWidget(self.btn_attendance_stats)
        self._sidebar_layout.addLayout(stats_row)

        # 专注：今日次数 / 时长卡片，紧跟在考勤状态之后
        self._sidebar_layout.addWidget(self.sidebar_focus_header)
        self._sidebar_layout.addWidget(self.focus_status_label)

        # 运势放在考勤状态之后，作为次要娱乐信息，不再抢占首屏高度。
        self.daily_fortune_widget = DailyFortuneWidget(config, self.sidebar)
        self._sidebar_layout.addWidget(self.daily_fortune_widget)

        self._sidebar_buttons = [self.btn_punch_in, self.btn_punch_out]
        self._update_focus_label()
        # 回顾和设置固定在侧栏底部，不随内容滚动
        self.btn_review = QPushButton("📊  月度 / 年度回顾")
        self.btn_review.setObjectName("sidebar_action")
        self.btn_review.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_review.setToolTip("查看专注、考勤、心情与日程的月/年汇总")
        self.btn_review.clicked.connect(self._open_review_dialog)
        self._sidebar_footer_layout.addWidget(self.btn_review)
        self._sidebar_buttons.append(self.btn_review)

        self.btn_mini_games = QPushButton("🎮  休闲小游戏")
        self.btn_mini_games.setObjectName("sidebar_action")
        self.btn_mini_games.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mini_games.setToolTip("打开小游戏选择窗口")
        self.btn_mini_games.setAccessibleName("打开休闲小游戏")
        self.btn_mini_games.clicked.connect(lambda: self._run_sidebar_action(self._open_mini_games))
        self._sidebar_footer_layout.addWidget(self.btn_mini_games)
        self._sidebar_buttons.append(self.btn_mini_games)

        self.btn_sidebar_settings = QPushButton("⚙  设置与数据")
        self.btn_sidebar_settings.setObjectName("sidebar_action")
        self.btn_sidebar_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sidebar_settings.setToolTip("外观、提醒、考勤规则与数据备份")
        self.btn_sidebar_settings.clicked.connect(
            lambda: self._run_sidebar_action(lambda: settings_controller.open_settings_dialog(self))
        )
        self._sidebar_footer_layout.addWidget(self.btn_sidebar_settings)
        self._sidebar_settings_hint = QLabel("外观 · 提醒 · 考勤 · 数据")
        self._sidebar_settings_hint.setObjectName("sidebar_subtitle")
        self._sidebar_footer_layout.addWidget(self._sidebar_settings_hint)
        self._sidebar_buttons.append(self.btn_sidebar_settings)
        self._sidebar_layout.addStretch(1)

    def _finish_layout(self, b) -> None:
        """收尾：挂上根布局、应用尺寸/主题、启动状态刷新定时器。"""
        self.sidebar.hide()
        self._root_layout.addWidget(self.content_widget)
        # 侧栏不再占根布局：它是覆盖在内容区右侧的抽屉，展开时主窗体尺寸不变
        self._apply_layout_metrics(b)
        self._apply_theme_geometry(b)
        self._setup_shortcuts()
        self._refresh_styles(b)
        self._sync_row_heights()
        self._update_attendance_ui()
        self._attendance_status_timer = QTimer(self)
        self._attendance_status_timer.setInterval(60_000)
        self._attendance_status_timer.timeout.connect(self._update_attendance_ui)
        self._attendance_status_timer.start()
        self._update_mood_button()
        self._refresh_schedule_ui()

    def _setup_shortcuts(self):
        for shortcut in self._shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._shortcuts.clear()
        search_sequence = QKeySequence(str(config.get("search_shortcut", "Ctrl+K")))
        search_text = search_sequence.toString(QKeySequence.SequenceFormat.PortableText)
        reserved = {"Ctrl+T", "Ctrl+Home", "PageUp", "PageDown", "Ctrl+,", "Ctrl+Q", "Esc"}
        if search_sequence.count() != 1 or not search_text or search_text in reserved:
            search_text = "Ctrl+K"
        for seq, slot in (
            ("Ctrl+T", self.goto_today),
            (search_text, self._open_global_search),
            ("Ctrl+Home", self.goto_today),
            ("PageUp", self.prev_month),
            ("PageDown", self.next_month),
            ("Ctrl+,", lambda: settings_controller.open_settings_dialog(self)),
            ("Ctrl+Q", self.quit_app),
            ("Esc", self._on_escape),
        ):
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(slot)
            self._shortcuts.append(sc)

    def _apply_theme_geometry(self, b: ThemeBundle):
        sidebar_width = b.layout.sidebar_width if self._sidebar_visible else 0
        min_content_width = b.layout.content_min_width
        self.content_widget.setMinimumWidth(min_content_width)
        self.sidebar.setFixedWidth(max(1, sidebar_width) if sidebar_width else 0)
        # 用缩放后的 bundle 尺寸，否则窗口永远停在基准尺寸：
        # 小屏下内部按 0.8 缩放、窗口却还是原尺寸，比例就乱了
        self.setFixedSize(b.window.width, b.window.height)
        margin = b.window.shadow_size if b.window.shadow_size > 0 else 1
        if sidebar_width:
            # 抽屉贴右侧、从顶栏下方开始：顶栏的导航/关闭按钮始终可点
            top = margin
            top_bar = getattr(self, "btn_prev", None)
            if top_bar is not None and top_bar.parentWidget() is not None:
                top = max(
                    margin,
                    top_bar.mapTo(self, top_bar.rect().bottomLeft()).y()
                    + max(4, round(4 * b.scale_factor)),
                )
            self.sidebar.setGeometry(
                self.width() - sidebar_width - margin,
                top,
                sidebar_width,
                self.height() - top - margin,
            )
        self.info_label.setFixedHeight(b.window.info_label_height)
        if (lay := self.layout()) is not None:
            lay.setContentsMargins(margin, margin, margin, margin)
        if b.window.shadow_size > 0:
            if self._shadow_effect is None:
                eff = QGraphicsDropShadowEffect(self)
                eff.setOffset(0, 0)
                self.content_widget.setGraphicsEffect(eff)
                self._shadow_effect = eff
            self._shadow_effect.setBlurRadius(b.window.shadow_size)
            self._shadow_effect.setColor(b.window.shadow_color)
        elif self._shadow_effect is not None:
            self.content_widget.setGraphicsEffect(None)
            self._shadow_effect = None

    def _apply_layout_metrics(self, b: ThemeBundle) -> None:
        metrics = b.layout
        margin = metrics.margin
        self._content_layout.setContentsMargins(margin, margin, margin, margin)
        self._content_layout.setSpacing(metrics.section_spacing)
        self._calendar_layout.setSpacing(metrics.section_spacing)
        for layout in (self._top_layout, self._info_row, self._action_row):
            layout.setSpacing(metrics.row_spacing)
        self.schedule_panel.setMaximumHeight(metrics.schedule_panel_max_height)
        if hasattr(self, "month_week_header"):
            self.month_week_header.setFixedHeight(max(28, round(32 * b.scale_factor)))
        self.week_view.setMinimumHeight(metrics.week_view_min_height)
        self.year_view.setMinimumHeight(metrics.year_view_min_height)
        self.weather_widget.setMinimumWidth(metrics.weather_min_width)
        self.attendance_status_label.setMinimumHeight(metrics.attendance_status_min_height)
        self.focus_status_label.setMinimumHeight(metrics.focus_status_min_height)
        sidebar_margin = metrics.sidebar_margin
        self._sidebar_layout.setContentsMargins(
            sidebar_margin, sidebar_margin, sidebar_margin, sidebar_margin
        )
        if hasattr(self, "_sidebar_footer_layout"):
            self._sidebar_footer_layout.setContentsMargins(
                sidebar_margin, 8, sidebar_margin, sidebar_margin
            )
        self._sidebar_layout.setSpacing(metrics.sidebar_spacing)
        self.btn_sidebar.setFixedWidth(b.window.nav_btn_width)
        self.btn_sidebar_close.setFixedSize(metrics.sidebar_close_size, metrics.sidebar_close_size)
        for button in self._sidebar_buttons:
            button.setMinimumHeight(metrics.sidebar_button_min_height)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sidebar_heading_layout.setSpacing(metrics.sidebar_heading_spacing)
        self._sidebar_header_layout.setSpacing(metrics.sidebar_header_spacing)
        self.schedule_panel.apply_theme(b)
        self.daily_fortune_widget.apply_theme(b)
        self.sidebar_services_widget.apply_theme(b)

    def _sync_row_heights(self) -> None:
        nav_h = max(
            self.btn_prev.sizeHint().height(),
            self.btn_next.sizeHint().height(),
            self.cal_title.sizeHint().height(),
        )
        for w in (
            self.btn_prev,
            self.btn_next,
            self.cal_title,
            self.btn_sidebar,
            self.btn_minimize,
            self.btn_close,
        ):
            w.setFixedHeight(nav_h)
        if hasattr(self, "header_sep"):
            self.header_sep.setFixedHeight(max(10, round(nav_h * 0.55)))

        action_buttons = (self.btn_mood, self.btn_today)
        fn_btn_h = max(btn.sizeHint().height() for btn in action_buttons)
        fn_btn_w = max(btn.sizeHint().width() for btn in action_buttons)
        for btn in action_buttons:
            btn.setFixedHeight(fn_btn_h)
            btn.setMinimumWidth(fn_btn_w)
