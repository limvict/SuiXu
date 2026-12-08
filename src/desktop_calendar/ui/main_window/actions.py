# coding: utf-8
"""功能入口：日程增删、番茄钟、日程提醒。"""

from __future__ import annotations

import logging
from datetime import date, datetime

from PyQt6.QtCore import QDate, Qt, QTimer
from PyQt6.QtWidgets import (
    QDialog,
    QInputDialog,
    QMessageBox,
    QToolTip,
)

from desktop_calendar.config.i18n import tr
from desktop_calendar.config.manager import config
from desktop_calendar.core.important_days import get_next_important_day_date
from desktop_calendar.ui.dialogs import (
    GameCenterDialog,
    GlobalSearchDialog,
    NaturalScheduleDialog,
    PomodoroDialog,
    ReminderCenterDialog,
    ScheduleDialog,
    SearchEntry,
    msg_error,
    msg_warn,
)
from desktop_calendar.utils.datetime_format import QT_DATE_FORMAT
from desktop_calendar.utils.logging_setup import APP_LOGGER_NAME

logger = logging.getLogger(APP_LOGGER_NAME)


class MainWindowActionsMixin:
    """功能入口：日程增删、番茄钟、日程提醒。"""

    def _open_schedule_dialog(self):
        dialog = ScheduleDialog(
            self._schedule_mgr,
            self.cal.selectedDate().toPyDate(),
            self,
            bundle=self.theme_mgr.current,
        )
        dialog.changed.connect(self._refresh_schedule_ui)
        dialog.date_changed.connect(self.cal.setSelectedDate)
        try:
            dialog.exec()
        finally:
            self._refresh_schedule_ui()
            dialog.deleteLater()

    def _open_mini_games(self) -> None:
        dialog = getattr(self, "_game_center_dialog", None)
        if dialog is None:
            dialog = GameCenterDialog(self, bundle=self.theme_mgr.current)
            dialog.destroyed.connect(self._on_game_center_destroyed)
            self._game_center_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_game_center_destroyed(self, _obj=None) -> None:
        self._game_center_dialog = None

    def _open_schedule_dialog_for(self, schedule_id: str) -> None:
        schedule = self._schedule_mgr.get(schedule_id)
        if schedule is None:
            return
        day = QDate.fromString(schedule.date, QT_DATE_FORMAT)
        if day.isValid():
            self.cal.setSelectedDate(day)
        dialog = ScheduleDialog(
            self._schedule_mgr,
            day.toPyDate() if day.isValid() else self.cal.selectedDate().toPyDate(),
            self,
            bundle=self.theme_mgr.current,
        )
        dialog.select_schedule(schedule_id)
        dialog.changed.connect(self._refresh_schedule_ui)
        dialog.date_changed.connect(self.cal.setSelectedDate)
        try:
            dialog.exec()
        finally:
            self._refresh_schedule_ui()
            dialog.deleteLater()

    def _quick_add_schedule(self) -> None:
        selected_date = self.cal.selectedDate().toPyDate()
        title, accepted = QInputDialog.getText(
            self,
            "快速添加日程",
            f"为 {selected_date.year:04d}年{selected_date.month:02d}月"
            f"{selected_date.day:02d}日 添加全天日程：",
        )
        if not accepted:
            return
        title = title.strip()
        if not title:
            QMessageBox.information(self, "快速添加日程", "请输入日程标题。")
            return
        try:
            self._schedule_mgr.add(
                title=title,
                date=selected_date.isoformat(),
            )
        except (OSError, ValueError, TypeError) as error:
            logger.exception("快速添加日程失败 date=%s", selected_date)
            msg_error(self, tr("msg.error"), f"无法添加日程：{error}")
            return
        self._refresh_schedule_ui()

    def _open_natural_schedule_dialog(self) -> None:
        dialog = NaturalScheduleDialog(
            self._schedule_mgr,
            self,
            bundle=self.theme_mgr.current,
            base_date=self.cal.selectedDate().toPyDate(),
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._refresh_schedule_ui()
                self._refresh_overview_views()
        finally:
            dialog.deleteLater()

    def _open_reminder_center(self) -> None:
        if self._reminder_center_open:
            return
        self._reminder_center_open = True
        dialog = ReminderCenterDialog(
            self._schedule_mgr,
            self._schedule_reminder,
            self,
            bundle=self.theme_mgr.current,
            pending=list(self._pending_reminder_items.values()),
            dismissed=self._dismissed_reminder_keys,
            on_action=self._handle_reminder_center_action,
        )
        try:
            dialog.exec()
        finally:
            self._reminder_center_open = False
            dialog.deleteLater()

    def _queue_reminder_item(self, item) -> None:
        today = date.today()
        if self._dismissed_reminder_date != today:
            self._dismissed_reminder_date = today
            self._dismissed_reminder_keys.clear()
        if item.date_text and item.date_text < today.isoformat():
            return
        if (
            item.key in self._dismissed_reminder_keys
            or f"@date:{item.date_text}" in self._dismissed_reminder_keys
        ):
            if item.ack_token:
                self.reminder_mgr.acknowledge_reminder(item.ack_token)
            return
        self._pending_reminder_items[item.key] = item

    def _handle_reminder_center_action(self, action: str, item) -> None:
        if action.startswith("snooze:"):
            minutes = int(action.split(":", 1)[1])
            if item.category == "schedule":
                self._pending_reminder_items.pop(item.key, None)
            else:
                snoozed = type(item)(
                    key=item.key,
                    category=item.category,
                    title=item.title,
                    subtitle=f"稍后提醒（{minutes} 分钟后）",
                    schedule_id=item.schedule_id,
                    date_text=date.today().isoformat(),
                    ack_token=item.ack_token,
                    payload=item.payload,
                )
                self._pending_reminder_items.pop(item.key, None)
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(
                    lambda reminder=snoozed, child=timer: (
                        self._queue_reminder_item(reminder),
                        child.deleteLater(),
                    )
                )
                timer.start(minutes * 60_000)
            return
        if action in ("handled", "dismiss_all_today"):
            if action == "dismiss_all_today":
                today = date.today().isoformat()
                self._dismissed_reminder_keys.add(f"@date:{today}")
                keys = [
                    key
                    for key, pending in self._pending_reminder_items.items()
                    if pending.date_text == today
                ]
                self._dismissed_reminder_keys.update(keys)
                ack_tokens = {
                    pending.ack_token
                    for pending in self._pending_reminder_items.values()
                    if pending.date_text == today and pending.ack_token
                }
                for key in keys:
                    self._pending_reminder_items.pop(key, None)
                for token in ack_tokens:
                    self.reminder_mgr.acknowledge_reminder(token)
            else:
                self._dismissed_reminder_keys.add(item.key)
                self._pending_reminder_items.pop(item.key, None)
            if item.ack_token and action != "dismiss_all_today":
                self.reminder_mgr.acknowledge_reminder(item.ack_token)
            return
        if action == "open":
            if item.category == "schedule" and item.schedule_id:
                self._open_schedule_dialog_for(item.schedule_id)
            elif item.category == "attendance":
                self.open_attendance_dialog()
            elif item.category == "important_day":
                if item.date_text:
                    self._select_search_date(item.date_text)
            elif item.category == "health":
                from desktop_calendar.ui.controllers import settings_controller

                settings_controller.open_settings_dialog(self)

    def _open_review_dialog(self) -> None:
        from desktop_calendar.ui.dialogs.review import ReviewDialog

        dialog = ReviewDialog(
            focus_log=self.focus_log,
            mood_store=self.mood_store,
            attendance_store=self.attendance_store,
            schedule_manager=self._schedule_mgr,
            important_days=config.get("important_days", []) or [],
            bundle=self.theme_mgr.current,
            selected_date=self.cal.selectedDate().toPyDate(),
            parent=self,
        )
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _open_global_search(self) -> None:
        dialog = GlobalSearchDialog(
            self._collect_search_entries(), self, bundle=self.theme_mgr.current
        )
        entry = None
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                entry = dialog.selected_entry
        finally:
            dialog.deleteLater()
        if entry is not None:
            QTimer.singleShot(0, lambda: self._activate_search_entry(entry))

    def _collect_search_entries(self) -> list[SearchEntry]:
        entries: list[SearchEntry] = []
        for title_key, action in (
            ("search.action.settings", "settings"),
            ("search.action.important_days", "important_days"),
            ("search.action.attendance", "attendance"),
            ("search.action.focus", "focus"),
            ("search.action.review", "review"),
            ("search.action.backup", "backup"),
            ("search.action.restore", "restore"),
            ("search.action.tasks", "tasks"),
            ("search.action.quick_schedule", "quick_schedule"),
            ("search.action.quick_task", "quick_task"),
            ("search.action.reminders", "reminders"),
            ("search.action.import_ics", "import_ics"),
        ):
            entries.append(SearchEntry("action", tr(title_key), tr("search.kind.action"), action))

        repeat_labels = {
            "none": "不重复",
            "daily": "每天",
            "weekly": "每周",
            "monthly": "每月",
            "yearly": "每年",
        }
        for schedule in self._schedule_mgr.all():
            meta = f"{schedule.date} {schedule.time_range}"
            if schedule.repeat != "none":
                meta += f" · {repeat_labels.get(schedule.repeat, schedule.repeat)}"
            if schedule.note:
                meta += f" · {schedule.note[:40]}"
            entries.append(
                SearchEntry(
                    "schedule",
                    schedule.title,
                    f"{tr('search.kind.schedule')} · {meta}",
                    schedule.id,
                    date_text=schedule.date,
                    done=schedule.done,
                )
            )

        for task in self._task_mgr.tasks():
            tags = tuple(task.tags)
            subtasks = ", ".join(item.title for item in task.subtasks)
            metadata = f"待办 · {task.priority} · {task.due_date} · {task.description} · {subtasks}"
            if tags:
                metadata += " · #" + " #".join(tags)
            entries.append(
                SearchEntry(
                    "task",
                    task.title,
                    metadata,
                    task.id,
                    date_text=task.due_date,
                    tags=tags,
                    done=task.done,
                )
            )

        for important_day in config.get("important_days", []) or []:
            if not isinstance(important_day, dict) or not important_day.get("name"):
                continue
            date_type = "农历" if important_day.get("type") == "lunar" else "公历"
            meta = (
                f"{tr('search.kind.important_day')} · {date_type} "
                f"{important_day.get('month', 0)}月{important_day.get('day', 0)}日"
            )
            next_day = get_next_important_day_date(important_day, date.today())
            entries.append(
                SearchEntry(
                    "important_day",
                    important_day["name"],
                    meta,
                    important_day,
                    date_text=next_day.isoformat() if next_day else "",
                )
            )

        for day, record in self.mood_store.all().items():
            mood = record.get("mood")
            label = tr(f"mood.option.{mood}") if mood else ""
            note = record.get("note", "")
            subtitle = f"{tr('search.kind.mood')} · {day}"
            if note:
                subtitle += f" · {note[:40]}"
            entries.append(SearchEntry("mood", f"{day} {label}", subtitle, day, date_text=day))
        return entries

    def _activate_search_entry(self, entry: SearchEntry) -> None:
        if entry.kind == "schedule":
            schedule = self._schedule_mgr.get(entry.payload)
            if schedule is not None:
                self._select_search_date(schedule.date)
                self._open_schedule_dialog_for(schedule.id)
        elif entry.kind == "task":
            from desktop_calendar.ui.dialogs import TasksDialog

            dialog = TasksDialog(self._task_mgr, self, bundle=self.theme_mgr.current)
            try:
                dialog.select_task(entry.payload)
                dialog.exec()
            finally:
                dialog.deleteLater()
        elif entry.kind == "important_day":
            next_date = get_next_important_day_date(entry.payload, date.today())
            if next_date is not None:
                self._select_search_date(next_date.isoformat())
        elif entry.kind == "mood":
            self._select_search_date(entry.payload)
            self._open_mood_dialog()
        elif entry.kind == "action":
            action = entry.payload
            if action == "settings":
                from desktop_calendar.ui.controllers import settings_controller

                settings_controller.open_settings_dialog(self)
            elif action == "important_days":
                from desktop_calendar.ui.controllers import settings_controller

                settings_controller.open_important_days_manager(self)
            elif action == "attendance":
                self.open_attendance_rule_dialog()
            elif action == "focus":
                self._open_pomodoro_dialog()
            elif action == "review":
                self._open_review_dialog()
            elif action == "backup":
                self._backup_all_data()
            elif action == "restore":
                self._restore_all_data()
            elif action == "tasks":
                from desktop_calendar.ui.dialogs import TasksDialog

                dialog = TasksDialog(self._task_mgr, self, bundle=self.theme_mgr.current)
                try:
                    dialog.exec()
                finally:
                    dialog.deleteLater()
            elif action == "quick_schedule":
                self._open_natural_schedule_dialog()
            elif action == "quick_task":
                title, accepted = QInputDialog.getText(self, "快速添加待办", "待办标题")
                if accepted and title.strip():
                    try:
                        self._task_mgr.add_task(title=title.strip())
                    except (OSError, ValueError, TypeError) as error:
                        logger.exception("快速添加待办失败")
                        msg_error(self, tr("msg.error"), f"无法添加待办：{error}")
            elif action == "reminders":
                self._open_reminder_center()
            elif action == "import_ics":
                from desktop_calendar.ui.dialogs import ICSImportDialog

                dialog = ICSImportDialog(self._schedule_mgr, self, bundle=self.theme_mgr.current)
                try:
                    if dialog.exec() == QDialog.DialogCode.Accepted:
                        self._refresh_schedule_ui()
                        self._refresh_overview_views()
                finally:
                    dialog.deleteLater()

    def _select_search_date(self, value) -> None:
        if isinstance(value, str):
            try:
                day = date.fromisoformat(value)
            except ValueError:
                return
        elif isinstance(value, date):
            day = value
        else:
            return
        if self.view_selector.currentData() != "month":
            self.set_calendar_view("month")
        self.cal.setSelectedDate(QDate(day.year, day.month, day.day))
        self.cal.setFocus()

    def _start_focus_for_schedule(self, schedule_id: str) -> None:
        schedule = self._schedule_mgr.get(schedule_id)
        if schedule is None:
            return
        timer = self._pomodoro_timer
        if timer.phase.value != "idle":
            msg_warn(
                self,
                tr("pomodoro.title"),
                "当前已有专注进行中，先结束或重置后再开始新的日程专注。",
            )
            return
        timer.set_goal(schedule.title)
        timer.set_schedule_id(schedule.id)
        self._open_pomodoro_dialog()
        if self._pomodoro_dialog is not None:
            self._pomodoro_dialog.set_goal(schedule.title)
        timer.start()

    def _create_schedule_from_timeline(
        self, day_iso: str, time_text: str, duration: int, title: str
    ) -> None:
        day = date.fromisoformat(day_iso)
        conflicts = self._schedule_mgr.conflicts(day, time_text, duration)
        if (
            conflicts
            and QMessageBox.question(
                self,
                "日程时间冲突",
                "该时间与以下日程重叠：\n"
                + "\n".join(f"• {item.time or '全天'} {item.title}" for item in conflicts)
                + "\n\n仍要创建吗？",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            self._schedule_mgr.add(
                title=title.strip(),
                date=day_iso,
                time=time_text,
                duration_minutes=max(15, int(duration)),
            )
        except (OSError, ValueError, TypeError) as error:
            logger.exception("时间轴新建日程失败")
            msg_error(self, tr("msg.error"), f"无法新建日程：{error}")
            return
        self._refresh_schedule_ui()
        self._refresh_overview_views()

    def _move_schedule_from_timeline(
        self, schedule_id: str, day_iso: str, time_text: str, duration: int
    ) -> None:
        day = date.fromisoformat(day_iso)
        conflicts = self._schedule_mgr.conflicts(day, time_text, duration, exclude_id=schedule_id)
        if (
            conflicts
            and QMessageBox.question(
                self,
                "日程时间冲突",
                "移动后会与以下日程重叠：\n"
                + "\n".join(f"• {item.time or '全天'} {item.title}" for item in conflicts)
                + "\n\n仍要移动吗？",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            updated = self._schedule_mgr.update(
                schedule_id,
                date=day_iso,
                time=time_text,
                duration_minutes=max(15, int(duration)),
            )
        except (OSError, ValueError, TypeError) as error:
            logger.exception("时间轴移动日程失败")
            msg_error(self, tr("msg.error"), f"无法移动日程：{error}")
            return
        if updated is None:
            return
        self.cal.setSelectedDate(QDate.fromString(day_iso, QT_DATE_FORMAT))
        self._refresh_schedule_ui()
        self._refresh_overview_views()

    def _run_data_maintenance(self) -> None:
        """启动后延迟执行：完整性检查 + 每日自动备份，不阻塞首屏。"""
        from desktop_calendar.core.full_backup import auto_backup, verify_data_files

        try:
            broken = verify_data_files()
        except Exception:
            logger.exception("数据完整性检查失败")
            broken = []
        if broken:
            logger.warning("检测到损坏的数据文件: %s", ", ".join(broken))
            try:
                self.tray_mgr.show_message(
                    "数据文件异常",
                    f"{', '.join(broken)} 无法读取，请从「设置 → 恢复备份」恢复。",
                    timeout_ms=8000,
                )
            except Exception:
                logger.exception("提示数据文件异常失败")
        if not config.get("auto_backup_enabled", True):
            return
        try:
            path = auto_backup()
        except Exception:
            logger.exception("自动备份失败")
            return
        if path is not None:
            logger.info("已生成每日自动备份: %s", path)

    def _backup_all_data(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        settings_controller.backup_all_data(self)

    def _restore_all_data(self) -> None:
        from desktop_calendar.ui.controllers import settings_controller

        settings_controller.restore_all_data(self)

    def _open_pomodoro_dialog(self, *_args) -> None:
        if self._pomodoro_dialog is not None:
            self._pomodoro_dialog.showNormal()
            self._pomodoro_dialog.raise_()
            self._pomodoro_dialog.activateWindow()
            return
        dialog = PomodoroDialog(
            self._pomodoro_timer,
            self,
            focus_log=self.focus_log,
            bundle=self.theme_mgr.current,
        )
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.destroyed.connect(self._clear_pomodoro_dialog)
        self._pomodoro_dialog = dialog
        dialog.show()

    def _clear_pomodoro_dialog(self, *_args) -> None:
        self._pomodoro_dialog = None

    def _on_pomodoro_work_completed(
        self,
        _round_index: int,
        work_seconds: int,
    ) -> None:
        minutes = max(1, round(work_seconds / 60))
        try:
            self.focus_log.add(
                minutes,
                title=self._pomodoro_timer.goal,
                schedule_id=self._pomodoro_timer.schedule_id,
                started_at=self._pomodoro_work_started_at,
            )
        except Exception:
            logger.exception("写入专注记录失败")
        self._pomodoro_timer.set_schedule_id("")
        self._update_focus_label()

    def _on_pomodoro_phase_changed(self, phase: str) -> None:
        if phase == "work":
            self._pomodoro_work_started_at = datetime.now()
        else:
            self._pomodoro_work_started_at = None

    def _on_pomodoro_phase_completed(self, phase: str, natural: bool) -> None:
        """阶段自然结束时提示（跳过/放弃不打扰）。"""
        if not natural:
            return
        self.sound_mgr.play("assets/alert.wav")
        timer = self._pomodoro_timer
        if phase == "work":
            round_no = timer.round_index
            long_due = round_no % timer.rounds_before_long == 0
            rest = timer.duration_seconds("long_break" if long_due else "short_break") // 60
            title = tr("pomodoro.work_done_title")
            body = tr("pomodoro.work_done_body").format(
                round=round_no,
                minutes=timer.duration_seconds("work") // 60,
                rest=rest,
            )
        elif phase in ("short_break", "long_break"):
            title = tr("pomodoro.break_done_title")
            body = tr("pomodoro.break_done_body").format(round=timer.round_index + 1)
        else:
            return

        if self.tray_mgr.show_message(title, body):
            return
        anchor = getattr(self, "focus_status_label", None)
        if self.isVisible() and anchor is not None:
            QToolTip.showText(
                anchor.mapToGlobal(anchor.rect().center()),
                f"{title}\n{body}",
                anchor,
                msecShowTime=8000,
            )
            return
        logger.info("番茄钟提示: %s / %s", title, body)

    def _on_health_reminder(self, kind: str) -> None:
        self.sound_mgr.play("assets/alert.wav")
        if kind == "rest":
            title = tr("health.rest_title")
            body = tr("health.rest_body")
        else:
            title = tr("health.water_title")
            body = tr("health.water_body")
        from desktop_calendar.ui.dialogs.reminder_center import ReminderItem

        self._queue_reminder_item(
            ReminderItem(
                key=f"health:{date.today().isoformat()}:{kind}:{datetime.now().isoformat(timespec='minutes')}",
                category="health",
                title=title,
                subtitle=body,
                date_text=date.today().isoformat(),
                payload=kind,
            )
        )
        if self.tray_mgr.show_message(title, body):
            return
        anchor = getattr(self, "focus_status_label", None)
        if self.isVisible() and anchor is not None:
            QToolTip.showText(
                anchor.mapToGlobal(anchor.rect().center()),
                f"{title}\n{body}",
                anchor,
                msecShowTime=8000,
            )
            return
        logger.info("健康提醒: %s / %s", title, body)

    def _on_schedule_due(self, _schedule_id: str, title: str) -> None:
        self.sound_mgr.play("assets/alert.wav")
        from desktop_calendar.ui.dialogs.reminder_center import ReminderItem

        schedule = self._schedule_mgr.get(_schedule_id)
        day = schedule.date if schedule is not None else date.today().isoformat()
        self._queue_reminder_item(
            ReminderItem(
                key=f"schedule:{_schedule_id}:{day}",
                category="schedule",
                title=title,
                subtitle="日程提醒已到期",
                schedule_id=_schedule_id,
                date_text=day,
            )
        )
