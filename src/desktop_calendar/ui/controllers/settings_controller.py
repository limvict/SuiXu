import copy
from datetime import datetime

from PyQt6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from desktop_calendar.config.i18n import tr
from desktop_calendar.config.manager import config, get_logger
from desktop_calendar.contracts.event_bus import EventType, event_bus
from desktop_calendar.core.full_backup import (
    BackupFormatError,
    BackupWriteError,
    create_backup,
    export_data_file,
    import_data_file,
    list_auto_backups,
    preview_data_file,
    preview_restore,
    restore_backup,
)
from desktop_calendar.core.important_days import normalize_important_days
from desktop_calendar.ui.calendar_wallpaper import (
    remove_stored_wallpaper,
    store_wallpaper,
)
from desktop_calendar.ui.controllers.startup import (
    apply_auto_start,
    check_auto_start,
)
from desktop_calendar.ui.dialogs import (
    AddImportantDayDialog,
    ImportantDaysDialog,
    SettingDialog,
    msg_error,
    msg_info,
)

logger = get_logger()
_DATA_TYPE_OPTIONS = (
    ("config", "配置"),
    ("schedules", "日程"),
    ("tasks", "待办"),
    ("moods", "心情"),
    ("focus_log", "专注记录"),
    ("attendance", "考勤"),
)


def open_settings_dialog(window) -> None:
    snapshot = config.snapshot()
    orig_opacity = float(snapshot.get("opacity", 0.92))

    mem_cfg = snapshot.get("important_day_cfg") or {}
    mem_remind = bool(mem_cfg.get("enable_remind", True))
    mem_sound = bool(mem_cfg.get("sound_enable", True))
    att_cfg = snapshot.get("attendance_cfg") or {}
    att_remind = bool(att_cfg.get("enable_remind", True))

    auto_start = check_auto_start()
    dlg = SettingDialog(
        snapshot,
        auto_start,
        orig_opacity,
        mem_remind,
        mem_sound,
        att_remind,
        window,
        bundle=window.theme_mgr.current,
        on_check_update=lambda dlg: window.update_ui.check_now(dlg),
    )
    dlg.preview_opacity_changed.connect(window.window_state.set_opacity)
    dlg.preview_sound_requested.connect(window.sound_mgr.play_preview)
    original_theme_name = window.theme_mgr.name
    dlg.theme_preview_requested.connect(window.theme_mgr.preview_theme)
    window.theme_mgr.theme_changed.connect(dlg.apply_theme_bundle)

    try:
        if dlg.exec() == QDialog.DialogCode.Accepted:
            apply_settings(window, dlg)
        else:
            window.window_state.set_opacity(orig_opacity)
            window.theme_mgr.preview_theme(original_theme_name)
    finally:
        window.theme_mgr.theme_changed.disconnect(dlg.apply_theme_bundle)
        # QDialog 无 parent 管理时 exec 后不会自动销毁；显式 deleteLater
        # 避免反复打开设置对话框在事件循环中累积 C++ 对象。
        dlg.deleteLater()


def _save_important_days(window, items) -> bool:
    """归一化并原子保存重要日子列表，成功后广播变更。"""
    normalized, skipped = normalize_important_days(items)
    try:
        config.replace_key_atomically("important_days", normalized, raise_on_error=True)
    except Exception as error:
        logger.exception("保存重要日子失败")
        msg_error(
            window, tr("msg.error"), tr("important_day.manage.save_failed").format(error=error)
        )
        return False
    if skipped:
        logger.info("重要日子保存：跳过 %d 条无效数据", skipped)
    event_bus.publish(EventType.IMPORTANT_DAYS_CHANGED, check_today=True)
    return True


def open_important_days_manager(window) -> None:
    """侧栏「管理」入口：独立打开重要日子管理，确定后立即保存并刷新。

    与设置对话框里的重要日子管理不同，这里没有「取消即回滚」的外层事务，
    所以只要用户点了确定就立刻落盘；写失败时保留磁盘上的旧数据并提示。
    """
    dlg = ImportantDaysDialog(
        config.get("important_days", []), window, bundle=window.theme_mgr.current
    )
    try:
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        raw = copy.deepcopy(dlg.get_result())
    finally:
        dlg.deleteLater()
    _save_important_days(window, raw)


def add_important_day(window) -> None:
    """侧栏空状态「添加重要日子」：直接打开新增表单并追加到现有列表。"""
    dlg = AddImportantDayDialog(window, bundle=window.theme_mgr.current)
    try:
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_item = dlg.get_data()
    finally:
        dlg.deleteLater()

    current = list(config.get("important_days", []) or [])
    current.append(new_item)
    _save_important_days(window, current)


def backup_all_data(window) -> None:
    default = f"calendar_full_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    path, _ = QFileDialog.getSaveFileName(
        window, tr("backup.full_dialog_title"), default, "ZIP (*.zip)"
    )
    if not path:
        return
    try:
        count, actual = create_backup(path)
    except Exception as error:
        logger.exception("完整备份失败")
        msg_error(window, tr("msg.error"), tr("backup.full_failed").format(error=error))
        return
    msg_info(
        window,
        tr("msg.success"),
        tr("backup.full_success").format(count=count, path=actual),
    )


def restore_all_data(window) -> None:
    path, _ = QFileDialog.getOpenFileName(
        window, tr("backup.full_restore_title"), "", "ZIP (*.zip)"
    )
    if not path:
        return
    try:
        previews = preview_restore(path)
    except BackupFormatError:
        msg_error(window, tr("msg.error"), tr("backup.full_format_error"))
        return
    except Exception as error:
        logger.exception("恢复备份预览失败")
        msg_error(window, tr("msg.error"), tr("backup.full_restore_failed").format(error=error))
        return
    lines = []
    for item in previews:
        current = (
            item.current_modified_at.strftime("%Y-%m-%d %H:%M:%S")
            if item.current_modified_at
            else "当前不存在"
        )
        lines.append(f"{item.name}（备份 {item.archive_size:,} 字节；当前修改：{current}）")
    QMessageBox.information(
        window, tr("backup.full_restore_title"), "恢复将覆盖以下文件：\n" + "\n".join(lines)
    )
    reply = QMessageBox.question(
        window,
        tr("backup.full_restore_confirm_title"),
        tr("backup.full_restore_confirm"),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if reply != QMessageBox.StandardButton.Yes:
        return
    try:
        count, safety = restore_backup(path)
    except BackupFormatError:
        msg_error(window, tr("msg.error"), tr("backup.full_format_error"))
        return
    except BackupWriteError as error:
        msg_error(window, tr("msg.error"), tr("backup.full_restore_failed").format(error=error))
        return
    except Exception as error:
        logger.exception("完整恢复失败")
        msg_error(window, tr("msg.error"), tr("backup.full_restore_failed").format(error=error))
        return
    msg_info(
        window,
        tr("msg.success"),
        tr("backup.full_restore_success").format(count=count, safety=safety),
    )


def show_backup_status(window) -> None:
    try:
        backups = list_auto_backups()
    except OSError as error:
        logger.exception("读取自动备份状态失败")
        msg_error(window, tr("msg.error"), tr("backup.full_restore_failed").format(error=error))
        return
    if not backups:
        msg_info(window, tr("setting.auto_backup_status"), "尚无自动备份。")
        return
    lines = []
    for item in backups:
        state = "正常" if item.healthy else f"异常：{item.error}"
        lines.append(
            f"{item.modified_at:%Y-%m-%d %H:%M:%S} · {item.path.name} · "
            f"{len(item.files)} 个文件 · {item.size_bytes:,} 字节 · {state}"
        )
    msg_info(window, tr("setting.auto_backup_status"), "\n".join(lines))


def _choose_data_type(window) -> str | None:
    labels = [label for _key, label in _DATA_TYPE_OPTIONS]
    label, accepted = QInputDialog.getItem(
        window, tr("setting.data_type_title"), tr("setting.data_type_prompt"), labels, 0, False
    )
    if not accepted:
        return None
    return next(key for key, value in _DATA_TYPE_OPTIONS if value == label)


def export_data_type(window) -> None:
    data_type = _choose_data_type(window)
    if data_type is None:
        return
    default = f"suixu_{data_type}_{datetime.now():%Y%m%d_%H%M%S}.json"
    path, _ = QFileDialog.getSaveFileName(
        window, tr("setting.export_data_type"), default, "JSON (*.json)"
    )
    if not path:
        return
    try:
        count, actual = export_data_file(data_type, path)
    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.exception("按类型导出数据失败 type=%s", data_type)
        msg_error(window, tr("msg.error"), tr("setting.data_type_failed").format(error=error))
        return
    msg_info(
        window,
        tr("msg.success"),
        tr("setting.data_type_exported").format(count=count, path=actual),
    )


def import_data_type(window) -> None:
    data_type = _choose_data_type(window)
    if data_type is None:
        return
    path, _ = QFileDialog.getOpenFileName(
        window, tr("setting.import_data_type"), "", "JSON (*.json)"
    )
    if not path:
        return
    try:
        preview = preview_data_file(path, data_type)
    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.exception("按类型导入数据预览失败 type=%s", data_type)
        msg_error(window, tr("msg.error"), tr("setting.data_type_failed").format(error=error))
        return
    current = (
        preview.current_modified_at.strftime("%Y-%m-%d %H:%M:%S")
        if preview.current_modified_at
        else "当前不存在"
    )
    prompt = tr("setting.data_type_import_confirm").format(
        name=preview.file_name, count=preview.record_count, modified=current
    )
    if (
        QMessageBox.question(
            window,
            tr("setting.import_data_type"),
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        != QMessageBox.StandardButton.Yes
    ):
        return
    try:
        count, safety = import_data_file(data_type, path)
    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.exception("按类型导入数据失败 type=%s", data_type)
        msg_error(window, tr("msg.error"), tr("setting.data_type_failed").format(error=error))
        return
    msg_info(
        window,
        tr("msg.success"),
        tr("setting.data_type_imported").format(count=count, safety=safety),
    )


def apply_settings(window, dlg: SettingDialog) -> None:
    # 完整快照：任何失败路径都回滚到此状态。
    # 注意 theme_mgr.current.name 与 snapshot["theme_name"] 可能不同
    # （ThemeManager 初始化时可能回写过磁盘），以内存 snapshot 为准。
    old_snapshot = config.snapshot()
    old_opacity = float(old_snapshot.get("opacity", 0.92))
    old_theme_name = old_snapshot.get("theme_name", window.theme_mgr.current.name)
    old_wallpaper = old_snapshot.get("calendar_wallpaper", "")

    new_cfg = copy.deepcopy(dlg.cfg)
    new_cfg["reminder_sound_path"] = dlg.get_reminder_sound_path()
    reminder_sound_path = new_cfg.get("reminder_sound_path", "")
    if reminder_sound_path:
        from desktop_calendar.infrastructure.audio import SoundManager

        try:
            new_cfg["reminder_sound_path"] = SoundManager.validate_custom_sound(reminder_sound_path)
        except (OSError, ValueError) as error:
            logger.warning("保存设置时提醒音文件不可用: %s", reminder_sound_path, exc_info=True)
            msg_error(
                window,
                tr("msg.error"),
                tr("setting.reminder_sound_invalid").format(error=error),
            )
            return
    wallpaper_sources = new_cfg.get("calendar_wallpapers") or []
    if not wallpaper_sources:
        single = new_cfg.get("calendar_wallpaper", "")
        wallpaper_sources = [single] if single else []
    stored_wallpapers = []
    for source in wallpaper_sources:
        if not source:
            continue
        try:
            stored_wallpapers.append(store_wallpaper(source))
        except (OSError, ValueError) as error:
            logger.exception("保存窗口壁纸失败")
            msg_error(window, tr("msg.error"), f"无法保存窗口壁纸：{error}")
            return
    new_cfg["calendar_wallpapers"] = stored_wallpapers
    new_cfg["calendar_wallpaper"] = stored_wallpapers[0] if stored_wallpapers else ""
    new_cfg["calendar_wallpaper_loop"] = bool(dlg.get_wallpaper_loop())
    new_cfg["calendar_wallpaper_interval_min"] = int(dlg.get_wallpaper_interval_min())
    new_cfg["calendar_wallpaper_overlay"] = int(new_cfg.get("calendar_wallpaper_overlay", 58))
    new_cfg["auto_backup_enabled"] = bool(dlg.get_auto_backup())

    # 主题：先切换，失败则沿用当前主题名。
    new_theme_name = dlg.get_theme_name()
    if new_theme_name and new_theme_name != window.theme_mgr.current.name:
        if not window.theme_mgr.set_theme(new_theme_name):
            new_theme_name = old_theme_name
    new_cfg["theme_name"] = new_theme_name or old_theme_name
    new_cfg["theme_auto_enabled"] = dlg.get_auto_theme_enabled()

    final_opacity = float(dlg.get_opacity())
    new_cfg["opacity"] = final_opacity

    new_cfg["important_days"] = copy.deepcopy(dlg.get_important_days())

    mem_cfg = dict(new_cfg.get("important_day_cfg") or {})
    mem_cfg["enable_remind"] = bool(dlg.get_mem_remind())
    mem_cfg["sound_enable"] = bool(dlg.get_mem_sound())
    new_cfg["important_day_cfg"] = mem_cfg
    att_cfg = dict(new_cfg.get("attendance_cfg") or {})
    att_cfg["enable_remind"] = bool(dlg.get_att_remind())
    att_cfg["enable_auto_punch_in"] = bool(dlg.get_att_auto_punch())
    att_cfg["enable_auto_punch_out"] = bool(dlg.get_att_auto_punch_out())
    att_cfg["enable_auto_punch"] = bool(
        att_cfg["enable_auto_punch_in"] or att_cfg["enable_auto_punch_out"]
    )
    new_cfg["attendance_cfg"] = att_cfg
    new_cfg["health_cfg"] = dict(dlg.get_health_cfg())

    def _rollback(reason: str) -> None:
        """回滚内存 + 主题 + 预览 opacity + 磁盘（尽力而为）。

        顺序：内存先回滚（保证后续读路径看到旧值），再回滚主题
        （set_theme 内部会 flush 主题名），最后尝试 flush 整体。
        任何子步骤失败只记日志——回滚本身已在异常路径上，不能让
        回滚失败再抛异常打断用户。
        """
        try:
            config.replace_all(old_snapshot, save=False)
        except Exception:
            logger.exception("回滚内存配置失败（可能残留不一致）")
        if window.theme_mgr.current.name != old_theme_name:
            try:
                window.theme_mgr.set_theme(old_theme_name)
            except Exception:
                logger.exception("回滚主题到 %r 失败", old_theme_name)
        try:
            window.window_state.set_opacity(old_opacity)
        except Exception:
            logger.exception("回滚窗口透明度失败")
        try:
            config.flush(raise_on_error=True)
        except Exception:
            logger.exception("回滚后 flush 仍失败，磁盘可能与内存不一致（%s）", reason)

    try:
        config.replace_all(new_cfg, save=False)
    except Exception as e:
        logger.exception("设置归一化失败: %s", e)
        _rollback("replace_all_failed")
        msg_error(window, tr("msg.error"), tr("setting.save_failed").format(error=e))
        return
    try:
        config.flush(raise_on_error=True)
    except Exception as e:
        logger.exception("设置保存失败: %s", e)
        _rollback("flush_failed")
        msg_error(window, tr("msg.error"), tr("setting.save_failed").format(error=e))
        return
    old_wallpapers = old_snapshot.get("calendar_wallpapers") or (
        [old_wallpaper] if old_wallpaper else []
    )
    for old_path in old_wallpapers:
        if old_path in stored_wallpapers:
            continue
        try:
            remove_stored_wallpaper(old_path)
        except OSError:
            logger.warning("清理旧窗口壁纸失败: %s", old_path, exc_info=True)

    for manager, name in (
        (window.attendance_reminder, "考勤提醒"),
        (window.attendance_auto_punch, "自动考勤"),
        (window.health_reminder, "健康提醒"),
    ):
        try:
            manager.reschedule()
        except Exception:
            logger.exception("设置变更后重排%s失败", name)
    window._update_attendance_ui()
    window.theme_mgr.set_auto_theme_enabled(new_cfg["theme_auto_enabled"])
    try:
        window.sound_mgr.set_custom_sound(new_cfg.get("reminder_sound_path"))
    except (OSError, ValueError) as error:
        logger.exception("应用提醒音设置失败")
        msg_error(
            window,
            tr("msg.error"),
            tr("setting.reminder_sound_invalid").format(error=error),
        )
    window.set_calendar_wallpapers(
        new_cfg["calendar_wallpapers"],
        new_cfg["calendar_wallpaper_overlay"],
        loop=new_cfg["calendar_wallpaper_loop"],
        interval_min=new_cfg["calendar_wallpaper_interval_min"],
    )

    # 落盘成功后才应用剩余 UI 状态。opacity 已被 preview 信号驱动过，
    # 但重要日子 / 自启还未生效。
    window.window_state.set_opacity(final_opacity)
    if old_snapshot.get("search_shortcut", "Ctrl+K") != new_cfg.get("search_shortcut", "Ctrl+K"):
        window._setup_shortcuts()

    event_bus.publish(EventType.IMPORTANT_DAYS_CHANGED, check_today=True)

    want_auto = dlg.get_auto_start_status()
    if want_auto != check_auto_start():
        apply_auto_start(window, want_auto)
