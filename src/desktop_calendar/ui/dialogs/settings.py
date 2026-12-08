# coding: utf-8
import copy
import json

from PyQt6.QtCore import QRectF, QSizeF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_calendar.config.constants import (
    HEALTH_REST_INTERVAL_MAX,
    HEALTH_REST_INTERVAL_MIN,
    HEALTH_REST_INTERVAL_MINUTES_DEFAULT,
    HEALTH_WATER_INTERVAL_MAX,
    HEALTH_WATER_INTERVAL_MIN,
    HEALTH_WATER_INTERVAL_MINUTES_DEFAULT,
    THEME_LIGHT,
    THEME_PRESETS_ORDER,
    WALLPAPER_INTERVAL_MAX,
    WALLPAPER_INTERVAL_MIN,
    WALLPAPER_INTERVAL_MINUTES_DEFAULT,
)
from desktop_calendar.config.i18n import tr
from desktop_calendar.config.manager import (
    atomic_write_json,
    get_logger,
    migrate_legacy_keys,
    normalize_config,
)
from desktop_calendar.core.important_days import normalize_important_days
from desktop_calendar.infrastructure.network.update_checker import CURRENT_VERSION
from desktop_calendar.ui.calendar_wallpaper import draw_wallpaper, load_wallpaper
from desktop_calendar.ui.theme import ThemeBundle
from desktop_calendar.utils.coerce import to_bool, to_int_clamped

from .attendance_rule import AttendanceRuleDialog
from .base import fit_dialog_to_screen, make_button_box
from .important_days import ImportantDaysDialog
from .messages import msg_error, msg_info

logger = get_logger()

__all__ = ["SettingDialog"]


class SettingDialog(QDialog):
    """设置对话框。"""

    preview_opacity_changed = pyqtSignal(float)
    theme_preview_requested = pyqtSignal(str)
    preview_sound_requested = pyqtSignal(str)

    def __init__(
        self,
        cfg,
        auto_start_state,
        opacity,
        important_day_remind,
        important_day_sound,
        attendance_remind,
        parent=None,
        bundle: ThemeBundle = None,
        on_check_update=None,
    ):
        super().__init__(parent)
        if bundle is None:
            raise ValueError("SettingDialog 需要 ThemeBundle")
        self._bundle = bundle
        self._on_check_update = on_check_update
        self.cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else {}
        if not isinstance(self.cfg.get("important_days"), list):
            self.cfg["important_days"] = []
        if not isinstance(self.cfg.get("important_day_cfg"), dict):
            self.cfg["important_day_cfg"] = {}
        # attendance_cfg 防御：导入的配置可能把它写成 list / null，
        # open_attendance_rule_dialog / _sync_widgets_to_cfg 都假定它是 dict。
        if not isinstance(self.cfg.get("attendance_cfg"), dict):
            self.cfg["attendance_cfg"] = {}
        if not isinstance(self.cfg.get("health_cfg"), dict):
            self.cfg["health_cfg"] = {}

        self._auto_start_state = bool(auto_start_state)
        self._autostart_dirty = False
        self._opacity_val = float(opacity)
        self.important_day_remind = bool(important_day_remind)
        self.important_day_sound = bool(important_day_sound)
        self.attendance_remind = bool(attendance_remind)

        # 导入相关状态：done() 在用户取消且导入过时用 _cfg_before_import
        # 还原 self.cfg，避免"导入后点取消，cfg 已变"的隐性副作用。
        self._imported = False
        self._cfg_before_import = None

        dlg = self._bundle.dialog
        self.setWindowTitle(tr("setting.title"))
        self.resize(*dlg.settings_size)
        self.setStyleSheet(dlg.qss_settings)

        main_layout = QVBoxLayout(self)
        mw = round(10 * self._bundle.scale_factor)
        main_layout.setContentsMargins(mw, mw, mw, mw)
        main_layout.setSpacing(round(8 * self._bundle.scale_factor))

        self.settings_tabs = QTabWidget(self)
        main_layout.addWidget(self.settings_tabs, stretch=1)

        general_page = QWidget(self.settings_tabs)
        general_layout = QVBoxLayout(general_page)
        general_layout.setContentsMargins(4, 0, 4, 0)
        general_layout.setSpacing(dlg.spacing)
        general_layout.addWidget(self._build_general_group())
        general_layout.addWidget(self._build_important_days_group())
        general_layout.addWidget(self._build_health_group())
        general_layout.addStretch(1)
        general_scroll = QScrollArea(self.settings_tabs)
        general_scroll.setWidgetResizable(True)
        general_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        general_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        general_scroll.setWidget(general_page)
        self.settings_tabs.addTab(general_scroll, tr("setting.tab.general"))

        appearance_page = QWidget(self.settings_tabs)
        appearance_layout = QVBoxLayout(appearance_page)
        appearance_layout.setContentsMargins(4, 0, 4, 0)
        appearance_layout.addWidget(self._build_appearance_group())
        appearance_layout.addStretch(1)
        self.settings_tabs.addTab(appearance_page, tr("setting.tab.appearance"))

        data_page = QWidget(self.settings_tabs)
        data_layout = QVBoxLayout(data_page)
        data_layout.setContentsMargins(4, 0, 4, 0)
        data_layout.setSpacing(round(8 * self._bundle.scale_factor))
        data_layout.addWidget(self._build_data_group())
        data_layout.addWidget(self._build_update_group())
        data_layout.addStretch(1)
        self.settings_tabs.addTab(data_page, tr("setting.tab.data"))

        self._btn_box = make_button_box(self)
        main_layout.addWidget(self._btn_box)
        preferred_size = (min(dlg.settings_size[0], 440), min(dlg.settings_size[1], 440))
        minimum_size = (
            round(360 * self._bundle.scale_factor),
            round(330 * self._bundle.scale_factor),
        )
        fit_dialog_to_screen(self, preferred_size, minimum_size=minimum_size)

    def _new_group(self, title: str, layout_cls):
        """统一 QGroupBox + 布局的创建：各组只关心往里放什么。"""
        group = QGroupBox(title)
        layout = layout_cls(group)
        layout.setSpacing(8)
        return group, layout

    def _build_data_group(self) -> QGroupBox:
        self.group_data, lay_data = self._new_group(tr("setting.data"), QGridLayout)
        self.btn_export = QPushButton(tr("setting.export"))
        self.btn_import = QPushButton(tr("setting.import"))
        self.btn_full_backup = QPushButton(tr("setting.full_backup"))
        self.btn_full_restore = QPushButton(tr("setting.full_restore"))
        self.btn_backup_status = QPushButton(tr("setting.auto_backup_status"))
        self.btn_export_type = QPushButton(tr("setting.export_data_type"))
        self.btn_import_type = QPushButton(tr("setting.import_data_type"))
        self.btn_export.clicked.connect(self._export_config)
        self.btn_import.clicked.connect(self._import_config)
        self.btn_full_backup.clicked.connect(self._full_backup)
        self.btn_full_restore.clicked.connect(self._full_restore)
        self.btn_backup_status.clicked.connect(self._show_backup_status)
        self.btn_export_type.clicked.connect(self._export_data_type)
        self.btn_import_type.clicked.connect(self._import_data_type)
        lay_data.addWidget(self.btn_export, 0, 0)
        lay_data.addWidget(self.btn_import, 0, 1)
        lay_data.addWidget(self.btn_full_backup, 1, 0)
        lay_data.addWidget(self.btn_full_restore, 1, 1)
        lay_data.addWidget(self.btn_backup_status, 2, 0, 1, 2)
        self.chk_auto_backup = QCheckBox(tr("setting.auto_backup"))
        self.chk_auto_backup.setToolTip(tr("setting.auto_backup_tip"))
        self.chk_auto_backup.setChecked(to_bool(self.cfg.get("auto_backup_enabled"), default=True))
        lay_data.addWidget(self.chk_auto_backup, 3, 0, 1, 2)
        lay_data.addWidget(self.btn_export_type, 4, 0)
        lay_data.addWidget(self.btn_import_type, 4, 1)
        return self.group_data

    def _full_backup(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        parent = self.parentWidget() or self
        settings_controller.backup_all_data(parent)

    def _full_restore(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        parent = self.parentWidget() or self
        settings_controller.restore_all_data(parent)

    def _show_backup_status(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        settings_controller.show_backup_status(self.parentWidget() or self)

    def _export_data_type(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        settings_controller.export_data_type(self.parentWidget() or self)

    def _import_data_type(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        settings_controller.import_data_type(self.parentWidget() or self)

    def _build_update_group(self) -> QGroupBox:
        """更新分组：显示当前版本 + 手动检查更新入口。"""
        self.group_update, lay_update = self._new_group(tr("setting.update"), QHBoxLayout)
        self.lbl_version = QLabel(tr("setting.current_version").format(version=CURRENT_VERSION))
        self.btn_check_update = QPushButton(tr("setting.check_update"))
        self.btn_check_update.setToolTip(tr("setting.check_update_tip"))
        self.btn_check_update.clicked.connect(self._request_check_update)
        # 没有回调时（例如独立构造对话框的测试）禁用，避免点了没反应
        self.btn_check_update.setEnabled(self._on_check_update is not None)
        lay_update.addWidget(self.lbl_version)
        lay_update.addStretch(1)
        lay_update.addWidget(self.btn_check_update)
        return self.group_update

    def _request_check_update(self) -> None:
        if self._on_check_update is None:
            return
        try:
            self._on_check_update(self)
        except Exception:
            logger.exception("检查更新入口调用失败")

    def _build_general_group(self) -> QGroupBox:
        self.group_general, lay_general = self._new_group(tr("setting.general"), QGridLayout)

        self.combo_theme = QComboBox()
        for code in THEME_PRESETS_ORDER:
            self.combo_theme.addItem(tr(f"theme.{code}"), code)
        idx_t = self.combo_theme.findData(self.cfg.get("theme_name", THEME_LIGHT))
        if idx_t >= 0:
            self.combo_theme.setCurrentIndex(idx_t)
        self.combo_theme.currentIndexChanged.connect(self._on_theme_preview_changed)

        self.chk_autostart = QCheckBox(tr("setting.autostart"))
        self.chk_autostart.setChecked(self._auto_start_state)
        self.chk_autostart.toggled.connect(self._on_autostart_toggled)

        self.chk_mem_remind = QCheckBox(tr("setting.important_day_remind"))
        self.chk_mem_remind.setChecked(self.important_day_remind)

        self.chk_mem_sound = QCheckBox(tr("setting.important_day_sound"))
        self.chk_mem_sound.setChecked(self.important_day_sound)

        sound_path = self.cfg.get("reminder_sound_path", "")
        self.reminder_sound_path = sound_path.strip() if isinstance(sound_path, str) else ""
        self.edit_reminder_sound = QLineEdit(self.reminder_sound_path, self)
        self.edit_reminder_sound.setReadOnly(True)
        self.edit_reminder_sound.setToolTip(tr("setting.reminder_sound_tip"))
        self._set_reminder_sound_path(self.reminder_sound_path)
        self.btn_reminder_sound_browse = QPushButton(tr("setting.reminder_sound_browse"))
        self.btn_reminder_sound_browse.clicked.connect(self._browse_reminder_sound)
        self.btn_reminder_sound_preview = QPushButton(tr("setting.reminder_sound_preview"))
        self.btn_reminder_sound_preview.clicked.connect(self._preview_reminder_sound)
        self.btn_reminder_sound_reset = QPushButton(tr("setting.reminder_sound_reset"))
        self.btn_reminder_sound_reset.clicked.connect(self._reset_reminder_sound)

        self.chk_att_remind = QCheckBox(tr("setting.attendance_remind"))
        self.chk_att_remind.setChecked(self.attendance_remind)
        self.chk_att_remind.setToolTip(tr("setting.attendance_remind_tip"))

        att_cfg = self.cfg.get("attendance_cfg") or {}
        legacy_auto = to_bool(att_cfg.get("enable_auto_punch"), default=False)
        self.chk_att_auto_punch = QCheckBox(tr("setting.attendance_auto_punch"))
        self.chk_att_auto_punch.setChecked(
            to_bool(att_cfg.get("enable_auto_punch_in"), default=legacy_auto)
        )
        self.chk_att_auto_punch.setToolTip(tr("setting.attendance_auto_punch_tip"))
        self.chk_att_auto_punch_out = QCheckBox(tr("setting.attendance_auto_punch_out"))
        self.chk_att_auto_punch_out.setChecked(
            to_bool(att_cfg.get("enable_auto_punch_out"), default=legacy_auto)
        )
        self.chk_att_auto_punch_out.setToolTip(tr("setting.attendance_auto_punch_out_tip"))
        self.search_shortcut = QLineEdit(str(self.cfg.get("search_shortcut", "Ctrl+K")), self)
        self.search_shortcut.setPlaceholderText("例如 Ctrl+K")
        self.search_shortcut.setToolTip(tr("setting.search_shortcut_tip"))

        lay_general.addWidget(self.chk_autostart, 0, 0, 1, 2)
        lay_general.addWidget(self.chk_att_remind, 1, 0, 1, 2)

        self.btn_att_rule = QPushButton(tr("setting.attendance_rule"))
        self.btn_att_rule.clicked.connect(self.open_attendance_rule_dialog)
        lay_general.addWidget(self.btn_att_rule, 2, 0, 1, 2)
        lay_general.addWidget(self.chk_att_auto_punch, 3, 0, 1, 2)
        lay_general.addWidget(self.chk_att_auto_punch_out, 4, 0, 1, 2)
        lay_general.addWidget(QLabel(tr("setting.search_shortcut"), self), 5, 0)
        lay_general.addWidget(self.search_shortcut, 5, 1)
        lay_general.addWidget(QLabel(tr("setting.reminder_sound"), self), 6, 0, 1, 2)
        lay_general.addWidget(self.edit_reminder_sound, 7, 0, 1, 2)
        sound_controls = QHBoxLayout()
        sound_controls.setSpacing(round(6 * self._bundle.scale_factor))
        for button in (
            self.btn_reminder_sound_browse,
            self.btn_reminder_sound_preview,
            self.btn_reminder_sound_reset,
        ):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            sound_controls.addWidget(button, stretch=1)
        lay_general.addLayout(sound_controls, 8, 0, 1, 2)
        return self.group_general

    def _browse_reminder_sound(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("setting.reminder_sound_browse"),
            "",
            "WAV (*.wav)",
        )
        if not path:
            return
        from desktop_calendar.infrastructure.audio import SoundManager

        try:
            normalized = SoundManager.validate_custom_sound(path)
        except (OSError, ValueError) as error:
            msg_error(
                self, tr("msg.error"), tr("setting.reminder_sound_invalid").format(error=error)
            )
            return
        self._set_reminder_sound_path(normalized)
        self.preview_sound_requested.emit(normalized)

    def _set_reminder_sound_path(self, path: str) -> None:
        self.reminder_sound_path = path
        self.edit_reminder_sound.setText(path or tr("setting.reminder_sound_default"))

    def _preview_reminder_sound(self) -> None:
        self.preview_sound_requested.emit(self.reminder_sound_path)

    def _reset_reminder_sound(self) -> None:
        self._set_reminder_sound_path("")
        self.preview_sound_requested.emit("")

    def _build_important_days_group(self) -> QGroupBox:
        """重要日子自己的配置组：提醒开关 + 声音 + 管理入口。"""
        self.group_important_days, lay_days = self._new_group(
            tr("setting.important_day_group"), QVBoxLayout
        )

        self.chk_mem_remind = QCheckBox(tr("setting.important_day_remind"))
        self.chk_mem_remind.setChecked(self.important_day_remind)
        self.chk_mem_sound = QCheckBox(tr("setting.important_day_sound"))
        self.chk_mem_sound.setChecked(self.important_day_sound)
        self.btn_mem = QPushButton(tr("setting.manage_important_days"))
        self.btn_mem.clicked.connect(self.open_mem_dialog)

        lay_days.addWidget(self.chk_mem_remind)
        lay_days.addWidget(self.chk_mem_sound)
        lay_days.addWidget(self.btn_mem)
        return self.group_important_days

    def _build_health_group(self) -> QGroupBox:
        """久坐休息 / 喝水提醒：开关 + 间隔，独立于番茄钟。"""
        self.group_health, lay_health = self._new_group(tr("setting.health"), QGridLayout)
        cfg = self.cfg.get("health_cfg") or {}

        self.chk_rest = QCheckBox(tr("setting.rest_reminder"))
        self.chk_rest.setChecked(to_bool(cfg.get("rest_enabled"), default=True))
        self.chk_rest.setToolTip(tr("setting.health_tip"))
        self.spin_rest = QSpinBox()
        self.spin_rest.setRange(HEALTH_REST_INTERVAL_MIN, HEALTH_REST_INTERVAL_MAX)
        self.spin_rest.setSuffix(tr("setting.minute_suffix"))
        self.spin_rest.setValue(
            to_int_clamped(
                cfg.get("rest_interval_min"),
                lo=HEALTH_REST_INTERVAL_MIN,
                hi=HEALTH_REST_INTERVAL_MAX,
                default=HEALTH_REST_INTERVAL_MINUTES_DEFAULT,
            )
        )

        self.chk_water = QCheckBox(tr("setting.water_reminder"))
        self.chk_water.setChecked(to_bool(cfg.get("water_enabled"), default=True))
        self.chk_water.setToolTip(tr("setting.health_tip"))
        self.spin_water = QSpinBox()
        self.spin_water.setRange(HEALTH_WATER_INTERVAL_MIN, HEALTH_WATER_INTERVAL_MAX)
        self.spin_water.setSuffix(tr("setting.minute_suffix"))
        self.spin_water.setValue(
            to_int_clamped(
                cfg.get("water_interval_min"),
                lo=HEALTH_WATER_INTERVAL_MIN,
                hi=HEALTH_WATER_INTERVAL_MAX,
                default=HEALTH_WATER_INTERVAL_MINUTES_DEFAULT,
            )
        )

        for row, (check, spin) in enumerate(
            ((self.chk_rest, self.spin_rest), (self.chk_water, self.spin_water))
        ):
            lay_health.addWidget(check, row, 0)
            lay_health.addWidget(QLabel(tr("setting.every")), row, 1)
            lay_health.addWidget(spin, row, 2)
            check.toggled.connect(spin.setEnabled)
            spin.setEnabled(check.isChecked())
        lay_health.setColumnStretch(0, 1)
        return self.group_health

    def _build_appearance_group(self) -> QGroupBox:
        self.group_appearance, lay_appearance = self._new_group(
            tr("setting.appearance"), QVBoxLayout
        )
        lay_appearance.setSpacing(6)
        theme_row = QHBoxLayout()
        self.lbl_theme = QLabel(tr("setting.theme"))
        theme_row.addWidget(self.lbl_theme)
        theme_row.addWidget(self.combo_theme, 1)
        lay_appearance.addLayout(theme_row)
        self.chk_theme_auto = QCheckBox(tr("setting.theme_auto"))
        self.chk_theme_auto.setChecked(to_bool(self.cfg.get("theme_auto_enabled"), default=False))
        self.chk_theme_auto.setToolTip(tr("setting.theme_auto_tip"))
        lay_appearance.addWidget(self.chk_theme_auto)
        self.lbl_op = QLabel(tr("setting.opacity"))
        self.slider_op = QSlider(Qt.Orientation.Horizontal)
        self.slider_op.setRange(60, 100)
        self.slider_op.setValue(int(self._opacity_val * 100))
        self.lbl_op_val = QLabel(f"{int(self._opacity_val * 100)}%")
        self.slider_op.valueChanged.connect(self._on_slider_change)

        lay_appearance.addWidget(self.lbl_op)
        self.lay_op = QHBoxLayout()
        self.lay_op.addWidget(self.slider_op, 1)
        self.lay_op.addWidget(self.lbl_op_val)
        lay_appearance.addLayout(self.lay_op)

        self.lbl_wallpaper = QLabel(tr("setting.calendar_wallpaper"))
        # 说明收进 tooltip：壁纸行保持单行高度，不再为一句提示多占一行
        self.lbl_wallpaper.setToolTip(tr("setting.calendar_wallpaper_tip"))
        self.wallpaper_preview = QLabel()
        preview_scale = self._bundle.scale_factor
        self.wallpaper_preview.setFixedSize(
            max(60, round(72 * preview_scale)), max(28, round(34 * preview_scale))
        )
        self.wallpaper_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wallpaper_preview.setStyleSheet(
            f"border: 1px solid {self._bundle.resolver.color('border_color')};border-radius: 6px;"
        )
        self.btn_wallpaper = QPushButton(tr("setting.calendar_wallpaper_change"))
        self.btn_wallpaper.clicked.connect(self._select_calendar_wallpaper)
        self.btn_wallpaper_clear = QPushButton(tr("setting.calendar_wallpaper_clear"))
        self.btn_wallpaper_clear.clicked.connect(self._clear_calendar_wallpaper)
        wallpaper_controls = QHBoxLayout()
        wallpaper_controls.addWidget(self.wallpaper_preview)
        wallpaper_controls.addWidget(self.btn_wallpaper, 1)
        wallpaper_controls.addWidget(self.btn_wallpaper_clear, 1)
        lay_appearance.addWidget(self.lbl_wallpaper)
        lay_appearance.addLayout(wallpaper_controls)

        self.lbl_wallpaper_overlay = QLabel(tr("setting.calendar_wallpaper_overlay"))
        self.slider_wallpaper_overlay = QSlider(Qt.Orientation.Horizontal)
        self.slider_wallpaper_overlay.setRange(20, 90)
        self.slider_wallpaper_overlay.setValue(int(self.cfg.get("calendar_wallpaper_overlay", 58)))
        self.lbl_wallpaper_overlay_val = QLabel(f"{self.slider_wallpaper_overlay.value()}%")
        self.slider_wallpaper_overlay.valueChanged.connect(self._on_wallpaper_overlay_changed)
        lay_appearance.addWidget(self.lbl_wallpaper_overlay)
        overlay_row = QHBoxLayout()
        overlay_row.addWidget(self.slider_wallpaper_overlay, 1)
        overlay_row.addWidget(self.lbl_wallpaper_overlay_val)
        lay_appearance.addLayout(overlay_row)

        loop_row = QHBoxLayout()
        self.chk_wallpaper_loop = QCheckBox(tr("setting.wallpaper_loop"))
        self.chk_wallpaper_loop.setChecked(
            to_bool(self.cfg.get("calendar_wallpaper_loop"), default=True)
        )
        self.chk_wallpaper_loop.setToolTip(tr("setting.wallpaper_loop_tip"))
        self.spin_wallpaper_interval = QSpinBox()
        self.spin_wallpaper_interval.setRange(WALLPAPER_INTERVAL_MIN, WALLPAPER_INTERVAL_MAX)
        self.spin_wallpaper_interval.setSuffix(tr("setting.minute_suffix"))
        self.spin_wallpaper_interval.setValue(
            to_int_clamped(
                self.cfg.get("calendar_wallpaper_interval_min"),
                lo=WALLPAPER_INTERVAL_MIN,
                hi=WALLPAPER_INTERVAL_MAX,
                default=WALLPAPER_INTERVAL_MINUTES_DEFAULT,
            )
        )
        self.chk_wallpaper_loop.toggled.connect(self.spin_wallpaper_interval.setEnabled)
        self.spin_wallpaper_interval.setEnabled(self.chk_wallpaper_loop.isChecked())
        loop_row.addWidget(self.chk_wallpaper_loop)
        loop_row.addStretch(1)
        loop_row.addWidget(QLabel(tr("setting.every")))
        loop_row.addWidget(self.spin_wallpaper_interval)
        lay_appearance.addLayout(loop_row)

        self._wallpapers = list(self.cfg.get("calendar_wallpapers") or [])
        if not self._wallpapers:
            single = self.cfg.get("calendar_wallpaper", "")
            if isinstance(single, str) and single:
                self._wallpapers = [single]
        self._wallpaper_path = self._wallpapers[0] if self._wallpapers else ""
        self._update_wallpaper_preview()
        return self.group_appearance

    def accept(self) -> None:
        sequence = QKeySequence(self.search_shortcut.text().strip())
        normalized = sequence.toString(QKeySequence.SequenceFormat.PortableText)
        fixed_shortcuts = {"Ctrl+T", "Ctrl+Home", "PageUp", "PageDown", "Ctrl+,", "Ctrl+Q", "Esc"}
        if sequence.count() != 1 or not normalized or normalized in fixed_shortcuts:
            QMessageBox.warning(self, tr("msg.error"), tr("setting.search_shortcut_invalid"))
            return
        self.search_shortcut.setText(normalized)
        # 多选壁纸等控件状态在 _wallpapers 里，确定时统一写回 cfg
        self._sync_widgets_to_cfg()
        super().accept()

    def done(self, r):
        """取消路径还原 cfg。

        _import_config 会改 self.cfg；用户点取消时如果不还原，调用方
        虽然不会 apply_settings，但 dlg.cfg 已与打开时不一致，后续
        误用（如导出）会得到混合状态。这里在 done 中回滚。
        """
        if r != QDialog.DialogCode.Accepted and self._imported:
            if self._cfg_before_import is not None:
                self.cfg = self._cfg_before_import
        super().done(r)

    def _on_slider_change(self, v: int):
        self._opacity_val = v / 100
        self.lbl_op_val.setText(f"{v}%")
        self.preview_opacity_changed.emit(self._opacity_val)

    def _select_calendar_wallpaper(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("setting.calendar_wallpaper"),
            "",
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not paths:
            return
        valid = []
        for path in paths:
            if load_wallpaper(path) is None:
                msg_error(self, tr("msg.error"), "无法读取所选图片。")
                continue
            if path not in self._wallpapers:
                self._wallpapers.append(path)
            valid.append(path)
        if valid:
            self._wallpaper_path = self._wallpapers[0]
        self._update_wallpaper_preview()

    def _clear_calendar_wallpaper(self) -> None:
        self._wallpapers = []
        self._wallpaper_path = ""
        self.cfg["calendar_wallpaper"] = ""
        self._update_wallpaper_preview()

    def _update_wallpaper_preview(self) -> None:
        base = tr("setting.calendar_wallpaper")
        if len(self._wallpapers) > 1:
            self.lbl_wallpaper.setText(
                base + tr("setting.wallpaper_count").format(n=len(self._wallpapers))
            )
        else:
            self.lbl_wallpaper.setText(base)
        pixmap = load_wallpaper(self._wallpaper_path)
        if pixmap is None:
            self.wallpaper_preview.setPixmap(QPixmap())
            self.wallpaper_preview.setText(tr("setting.calendar_wallpaper_none"))
            return
        self.wallpaper_preview.setText("")
        preview = QPixmap(self.wallpaper_preview.size())
        preview.fill(QColor(self._bundle.calendar_colors["normal_cell_bg"]))
        painter = QPainter(preview)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_wallpaper(
            painter,
            QRectF(preview.rect()),
            QSizeF(preview.size()),
            pixmap,
            self._bundle.calendar_colors["normal_cell_bg"],
            self.slider_wallpaper_overlay.value(),
            radius=6,
        )
        painter.setPen(QColor(self._bundle.resolver.color("date_text_color")))
        font = QFont(self._bundle.fonts.global_)
        font.setPointSizeF(max(8.0, font.pointSizeF()))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(0, 7, preview.width(), 30), Qt.AlignmentFlag.AlignCenter, "18")
        font.setPointSizeF(max(7.0, font.pointSizeF() - 2))
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(self._bundle.calendar_colors["normal_lunar_color"]))
        painter.drawText(QRectF(0, 33, preview.width(), 18), Qt.AlignmentFlag.AlignCenter, "初一")
        painter.end()
        self.wallpaper_preview.setPixmap(preview)

    def _on_wallpaper_overlay_changed(self, value: int) -> None:
        self.cfg["calendar_wallpaper_overlay"] = value
        self.lbl_wallpaper_overlay_val.setText(f"{value}%")
        self._update_wallpaper_preview()

    def _on_theme_preview_changed(self, _index: int) -> None:
        name = self.get_theme_name()
        if name:
            self.theme_preview_requested.emit(name)

    def apply_theme_bundle(self, bundle: ThemeBundle) -> None:
        self._bundle = bundle
        self.setStyleSheet(bundle.dialog.qss_settings)
        self.wallpaper_preview.setStyleSheet(
            f"border: 1px solid {bundle.resolver.color('border_color')};border-radius: 6px;"
        )
        self._update_wallpaper_preview()

    def _sync_widgets_to_cfg(self) -> None:
        """把当前控件状态同步到 self.cfg。

        _export_config 与 apply_settings 都需要"控件 → cfg"的方向。
        apply_settings 在 settings_controller 里（不能循环 import），
        这里独立实现一遍，字段与 apply_settings 保持一致。
        """
        self.cfg["opacity"] = self._opacity_val
        self.cfg["theme_name"] = self.get_theme_name()
        self.cfg["theme_auto_enabled"] = self.get_auto_theme_enabled()
        self.cfg["calendar_wallpaper"] = self._wallpaper_path
        self.cfg["calendar_wallpapers"] = list(self._wallpapers)
        self.cfg["calendar_wallpaper_loop"] = self.chk_wallpaper_loop.isChecked()
        self.cfg["calendar_wallpaper_interval_min"] = self.spin_wallpaper_interval.value()
        self.cfg["calendar_wallpaper_overlay"] = self.slider_wallpaper_overlay.value()
        self.cfg["auto_backup_enabled"] = self.chk_auto_backup.isChecked()
        self.cfg["search_shortcut"] = self.search_shortcut.text().strip() or "Ctrl+K"
        self.cfg["reminder_sound_path"] = self.reminder_sound_path
        mem_cfg = dict(self.cfg.get("important_day_cfg") or {})
        mem_cfg["enable_remind"] = self.chk_mem_remind.isChecked()
        mem_cfg["sound_enable"] = self.chk_mem_sound.isChecked()
        self.cfg["important_day_cfg"] = mem_cfg
        # important_days 已在 self.cfg 里（open_mem_dialog 更新过）
        att_cfg = dict(self.cfg.get("attendance_cfg") or {})
        att_cfg["enable_remind"] = self.chk_att_remind.isChecked()
        att_cfg["enable_auto_punch_in"] = self.chk_att_auto_punch.isChecked()
        att_cfg["enable_auto_punch_out"] = self.chk_att_auto_punch_out.isChecked()
        # 总开关保留给旧代码/侧栏状态读取
        att_cfg["enable_auto_punch"] = bool(
            att_cfg["enable_auto_punch_in"] or att_cfg["enable_auto_punch_out"]
        )
        self.cfg["attendance_cfg"] = att_cfg
        health_cfg = dict(self.cfg.get("health_cfg") or {})
        health_cfg["rest_enabled"] = self.chk_rest.isChecked()
        health_cfg["rest_interval_min"] = self.spin_rest.value()
        health_cfg["water_enabled"] = self.chk_water.isChecked()
        health_cfg["water_interval_min"] = self.spin_water.value()
        self.cfg["health_cfg"] = health_cfg

    def _export_config(self):
        # 先同步控件状态：导出的是"用户当前看到的配置"，
        # 而非"打开对话框时的快照"。
        self._sync_widgets_to_cfg()

        path, _ = QFileDialog.getSaveFileName(
            self, tr("msg.export_title"), "calendar_config.json", "JSON (*.json)"
        )
        if not path:
            return
        try:
            atomic_write_json(path, self.cfg)
            msg_info(self, tr("msg.success"), tr("msg.export_success"))
        except Exception as e:
            msg_error(self, tr("msg.error"), tr("msg.export_failed").format(error=e))

    def _import_config(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("msg.import_title"), "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("root is not a dict")
        except Exception as e:
            msg_error(self, tr("msg.error"), tr("msg.import_format_error").format(error=e))
            return
        # 旧版导出文件可能仍是 memorial_* 键，先迁移再合并
        data = migrate_legacy_keys(data)
        # 记录导入前的 cfg：用户点"取消"时 done() 用它还原。
        # 只在首次导入时记录——多次导入后取消应回到"打开对话框时"
        # 的状态，而不是最后一次导入前的状态。
        if not self._imported:
            self._cfg_before_import = copy.deepcopy(self.cfg)

        # merge：文件中的键覆盖，其余保留用户已做的改动
        for k, v in data.items():
            if (
                k == "important_day_cfg"
                and isinstance(v, dict)
                and isinstance(self.cfg.get(k), dict)
            ):
                merged = dict(self.cfg[k])
                merged.update(v)
                self.cfg[k] = merged
            else:
                self.cfg[k] = v

        # 归一化：导入的配置可能来自旧版本或手动编辑，字段类型不可信。
        # 在 UI 边界归一化而非等 apply_settings 时崩，让"导入"就是"得到
        # 一个合法配置"，用户点确定后行为可预期。
        self.cfg = normalize_config(self.cfg)
        normalized, skipped = normalize_important_days(self.cfg.get("important_days", []))
        self.cfg["important_days"] = normalized
        if skipped:
            logger.info(f"导入配置：共跳过 {skipped} 条无效重要日子")

        self._reload_from_cfg()
        self._imported = True
        msg_info(self, tr("msg.success"), tr("msg.import_success"))

    def _on_autostart_toggled(self, _checked: bool) -> None:
        self._autostart_dirty = True

    def _reload_from_cfg(self):
        """导入配置后刷新控件；blockSignals 防预览信号闪一下。"""
        widgets = (
            self.chk_mem_remind,
            self.chk_mem_sound,
            self.chk_att_remind,
            self.chk_att_auto_punch,
            self.chk_att_auto_punch_out,
            self.chk_rest,
            self.spin_rest,
            self.chk_water,
            self.spin_water,
            self.slider_op,
            self.chk_autostart,
            self.combo_theme,
            self.chk_theme_auto,
            self.chk_wallpaper_loop,
            self.spin_wallpaper_interval,
            self.slider_wallpaper_overlay,
            self.edit_reminder_sound,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            mem_cfg = self.cfg.get("important_day_cfg") or {}
            self.chk_mem_remind.setChecked(
                to_bool(mem_cfg.get("enable_remind", True), default=True)
            )
            self.chk_mem_sound.setChecked(to_bool(mem_cfg.get("sound_enable", True), default=True))
            att_cfg = self.cfg.get("attendance_cfg") or {}
            legacy_auto = to_bool(att_cfg.get("enable_auto_punch"), default=False)
            self.chk_att_remind.setChecked(
                to_bool(att_cfg.get("enable_remind", True), default=True)
            )
            self.chk_att_auto_punch.setChecked(
                to_bool(att_cfg.get("enable_auto_punch_in"), default=legacy_auto)
            )
            self.chk_att_auto_punch_out.setChecked(
                to_bool(att_cfg.get("enable_auto_punch_out"), default=legacy_auto)
            )
            health_cfg = self.cfg.get("health_cfg") or {}
            self.chk_rest.setChecked(to_bool(health_cfg.get("rest_enabled", True), default=True))
            self.spin_rest.setValue(
                to_int_clamped(
                    health_cfg.get("rest_interval_min"),
                    lo=HEALTH_REST_INTERVAL_MIN,
                    hi=HEALTH_REST_INTERVAL_MAX,
                    default=HEALTH_REST_INTERVAL_MINUTES_DEFAULT,
                )
            )
            self.spin_rest.setEnabled(self.chk_rest.isChecked())
            self.chk_water.setChecked(to_bool(health_cfg.get("water_enabled", True), default=True))
            self.spin_water.setValue(
                to_int_clamped(
                    health_cfg.get("water_interval_min"),
                    lo=HEALTH_WATER_INTERVAL_MIN,
                    hi=HEALTH_WATER_INTERVAL_MAX,
                    default=HEALTH_WATER_INTERVAL_MINUTES_DEFAULT,
                )
            )
            self.spin_water.setEnabled(self.chk_water.isChecked())
            # 只有用户没主动改过时才回填快照；改过则保留 UI 状态，
            # 由 apply_settings 走 want_auto != check_auto_start() 分支落盘。
            if not self._autostart_dirty:
                self.chk_autostart.setChecked(self._auto_start_state)

            try:
                op = float(self.cfg.get("opacity", 0.92))
            except (TypeError, ValueError):
                op = 0.92
            op = max(0.6, min(1.0, op))
            self.slider_op.setValue(int(op * 100))
            self._opacity_val = op
            self.lbl_op_val.setText(f"{int(op * 100)}%")

            idx_t = self.combo_theme.findData(self.cfg.get("theme_name", THEME_LIGHT))
            if idx_t >= 0:
                self.combo_theme.setCurrentIndex(idx_t)
            self.chk_theme_auto.setChecked(
                to_bool(self.cfg.get("theme_auto_enabled"), default=False)
            )
            self._wallpapers = list(self.cfg.get("calendar_wallpapers") or [])
            if not self._wallpapers:
                single = self.cfg.get("calendar_wallpaper", "")
                if isinstance(single, str) and single:
                    self._wallpapers = [single]
            self._wallpaper_path = self._wallpapers[0] if self._wallpapers else ""
            sound_path = self.cfg.get("reminder_sound_path", "")
            self._set_reminder_sound_path(sound_path if isinstance(sound_path, str) else "")
            self.slider_wallpaper_overlay.setValue(
                int(self.cfg.get("calendar_wallpaper_overlay", 58))
            )
            self.lbl_wallpaper_overlay_val.setText(f"{self.slider_wallpaper_overlay.value()}%")
            self.chk_wallpaper_loop.setChecked(
                to_bool(self.cfg.get("calendar_wallpaper_loop"), default=True)
            )
            self.spin_wallpaper_interval.setValue(
                to_int_clamped(
                    self.cfg.get("calendar_wallpaper_interval_min"),
                    lo=WALLPAPER_INTERVAL_MIN,
                    hi=WALLPAPER_INTERVAL_MAX,
                    default=WALLPAPER_INTERVAL_MINUTES_DEFAULT,
                )
            )
            self.spin_wallpaper_interval.setEnabled(self.chk_wallpaper_loop.isChecked())
            self._update_wallpaper_preview()

        finally:
            for w in widgets:
                w.blockSignals(False)

    def open_mem_dialog(self):
        dlg = ImportantDaysDialog(self.cfg.get("important_days", []), self, bundle=self._bundle)
        try:
            if dlg.exec():
                # get_result 返回 dlg 内部 list 引用，deepcopy 切断别名：
                # 若未来 ImportantDaysDialog 在 exec 后仍操作 important_day_list，
                # 不会污染 self.cfg。
                self.cfg["important_days"] = copy.deepcopy(dlg.get_result())
        finally:
            dlg.deleteLater()

    def open_attendance_rule_dialog(self) -> None:
        """打开考勤规则子对话框，确定后只写回 work_rule 段。"""
        att_cfg = self.cfg.get("attendance_cfg")
        if not isinstance(att_cfg, dict):
            att_cfg = {}
        work_rule = att_cfg.get("work_rule")
        if not isinstance(work_rule, dict):
            work_rule = {}
        dlg = AttendanceRuleDialog(work_rule, self, bundle=self._bundle)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            new_rule = dlg.get_rule()
        finally:
            dlg.deleteLater()
        # 只写回 work_rule，att_cfg 里其余字段（enable_remind 等）
        # 原样保留。
        att_cfg = dict(att_cfg)
        att_cfg["work_rule"] = new_rule
        self.cfg["attendance_cfg"] = att_cfg

    def get_auto_start_status(self) -> bool:
        return self.chk_autostart.isChecked()

    def get_opacity(self) -> float:
        return self._opacity_val

    def get_important_days(self):
        return self.cfg.get("important_days", [])

    def get_mem_remind(self) -> bool:
        return self.chk_mem_remind.isChecked()

    def get_mem_sound(self) -> bool:
        return self.chk_mem_sound.isChecked()

    def get_reminder_sound_path(self) -> str:
        return self.reminder_sound_path

    def get_att_remind(self) -> bool:
        return self.chk_att_remind.isChecked()

    def get_att_auto_punch(self) -> bool:
        return self.chk_att_auto_punch.isChecked()

    def get_att_auto_punch_out(self) -> bool:
        return self.chk_att_auto_punch_out.isChecked()

    def get_calendar_wallpapers(self) -> list[str]:
        return list(self._wallpapers)

    def get_wallpaper_loop(self) -> bool:
        return self.chk_wallpaper_loop.isChecked()

    def get_wallpaper_interval_min(self) -> int:
        return self.spin_wallpaper_interval.value()

    def get_auto_backup(self) -> bool:
        return self.chk_auto_backup.isChecked()

    def get_health_cfg(self) -> dict:
        return {
            "rest_enabled": self.chk_rest.isChecked(),
            "rest_interval_min": self.spin_rest.value(),
            "water_enabled": self.chk_water.isChecked(),
            "water_interval_min": self.spin_water.value(),
        }

    def get_theme_name(self) -> str:
        return self.combo_theme.currentData() or THEME_LIGHT

    def get_auto_theme_enabled(self) -> bool:
        return self.chk_theme_auto.isChecked()
