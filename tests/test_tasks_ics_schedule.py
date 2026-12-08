from datetime import date

from PyQt6.QtCore import QItemSelectionModel, Qt

from desktop_calendar.core import full_backup
from desktop_calendar.core.schedule import ScheduleManager
from desktop_calendar.core.tasks import Subtask, TaskManager
from desktop_calendar.ui.dialogs.natural_schedule import NaturalScheduleDialog
from desktop_calendar.ui.dialogs.tasks import TasksDialog


def test_task_lists_subtasks_tags_and_stats_survive_reload(tmp_path):
    path = tmp_path / "tasks.json"
    manager = TaskManager(path)
    work = manager.add_list("工作")
    task = manager.add_task(
        list_id=work.id,
        title="准备评审",
        due_date="2024-06-03",
        priority="high",
        tags=["#项目", "会议"],
        subtasks=[Subtask("one", "整理材料"), Subtask("two", "预约会议室")],
    )

    assert manager.completion_stats(work.id) == (0, 1)
    assert manager.toggle_subtask(task.id, "one")
    assert manager.toggle_done(task.id)
    assert TaskManager(path).get(task.id).subtasks[0].done
    assert TaskManager(path).get(task.id).tags == ["项目", "会议"]
    assert TaskManager(path).get(task.id).due_date == "2024-06-03"
    assert TaskManager(path).completion_stats(work.id) == (1, 1)


def test_task_manager_rolls_back_invalid_or_failed_updates(tmp_path, monkeypatch):
    manager = TaskManager(tmp_path / "tasks.json")
    task = manager.add_task(title="原任务")

    try:
        manager.update_task(task.id, priority="urgent")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid priority should be rejected")
    assert manager.get(task.id).priority == "normal"

    def fail_save():
        raise OSError("disk unavailable")

    monkeypatch.setattr(manager, "save", fail_save)
    try:
        manager.toggle_done(task.id)
    except OSError:
        pass
    else:
        raise AssertionError("failed writes should be reported")
    assert not manager.get(task.id).done


def test_corrupt_task_file_is_backed_up_before_recovery(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text("{broken", encoding="utf-8")

    manager = TaskManager(path)

    assert manager.lists()[0].id == "inbox"
    assert path.with_suffix(".json.bak").read_text(encoding="utf-8") == "{broken"


def test_full_backup_contains_task_data(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "tasks.json").write_text(
        '{"version":1,"lists":[{"id":"inbox","name":"收集箱"}],"tasks":[]}',
        encoding="utf-8",
    )
    target = tmp_path / "backup.zip"

    count, _ = full_backup.create_backup(str(target), data_dir=str(data_dir))

    assert count == 1
    (data_dir / "tasks.json").unlink()
    restored, _ = full_backup.restore_backup(str(target), data_dir=str(data_dir))
    assert restored == 1
    assert "收集箱" in (data_dir / "tasks.json").read_text(encoding="utf-8")


def test_ics_preview_imports_single_events_and_skips_recurrence(tmp_path):
    from desktop_calendar.core.ics_import import parse_ics

    content = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
DTSTART:20240603T090000
DTEND:20240603T103000
SUMMARY:项目\\,评审
DESCRIPTION:准备\\n材料
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20240604
RRULE:FREQ=WEEKLY
SUMMARY:周会
END:VEVENT
END:VCALENDAR
"""
    preview = parse_ics(content)
    assert len(preview.events) == 1
    assert preview.events[0].title == "项目,评审"
    assert preview.events[0].date == "2024-06-03"
    assert preview.events[0].time == "09:00"
    assert preview.events[0].duration_minutes == 90
    assert len(preview.skipped) == 1
    assert "重复规则不支持" in preview.skipped[0]


def test_ics_dialog_imports_after_preview_and_deduplicates(qapp, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    from desktop_calendar.ui.dialogs.ics_import import ICSImportDialog

    path = tmp_path / "calendar.ics"
    path.write_text(
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20240603\n"
        "SUMMARY:规划\nEND:VEVENT\nEND:VCALENDAR\n",
        encoding="utf-8",
    )
    manager = ScheduleManager(tmp_path / "schedules.json")
    monkeypatch.setattr(QMessageBox, "information", lambda *_args: QMessageBox.StandardButton.Ok)

    first = ICSImportDialog(manager, path=str(path))
    try:
        assert first.preview is not None
        first._import_events()
        assert first.imported_count == 1
    finally:
        first.deleteLater()

    second = ICSImportDialog(manager, path=str(path))
    try:
        second._import_events()
        assert second.imported_count == 0
        assert second.skipped_duplicates == 1
        assert len(manager.all()) == 1
    finally:
        second.deleteLater()


def test_backup_listing_and_restore_preview_show_current_files(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    current = data_dir / "schedules.json"
    current.write_text('{"items":[]}', encoding="utf-8")
    backup_path = data_dir / "backups" / "auto-backup-20240603-120000.zip"
    full_backup.create_backup(str(backup_path), data_dir=str(data_dir))

    backups = full_backup.list_auto_backups(str(data_dir))
    preview = full_backup.preview_restore(str(backup_path), data_dir=str(data_dir))

    assert len(backups) == 1 and backups[0].healthy
    assert preview[0].name == "schedules.json"
    assert preview[0].current_modified_at is not None


def test_export_and_import_one_data_type_creates_safety_snapshot(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source_manager = ScheduleManager(source_dir / "schedules.json")
    source_manager.add(title="源数据", date="2024-06-03")
    exported = tmp_path / "schedules-export.json"
    count, _ = full_backup.export_data_file("schedules", str(exported), str(source_dir))
    assert count == 1

    target_manager = ScheduleManager(target_dir / "schedules.json")
    target_manager.add(title="现有数据", date="2024-06-04")
    preview = full_backup.preview_data_file(str(exported), "schedules", str(target_dir))
    assert preview.record_count == 1
    assert preview.current_modified_at is not None

    imported, safety = full_backup.import_data_file("schedules", str(exported), str(target_dir))

    assert imported == 1
    assert safety.is_file()
    assert [item.title for item in ScheduleManager(target_dir / "schedules.json").all()] == [
        "源数据"
    ]


def test_recurring_occurrence_can_be_moved_edited_or_skipped_individually(tmp_path):
    path = tmp_path / "schedules.json"
    manager = ScheduleManager(path)
    series = manager.add(
        title="每周同步",
        date="2024-06-03",
        time="09:00",
        repeat="weekly",
    )
    moved_day = date(2024, 6, 10)
    occurrence_id = f"{series.id}@{moved_day.isoformat()}"

    assert manager.get(occurrence_id).title == "每周同步"
    assert (
        manager.update(occurrence_id, title="本周项目复盘", date="2024-06-11").title == "每周同步"
    )
    manager = ScheduleManager(path)
    assert [item.title for item in manager.on(moved_day)] == []
    assert manager.on(date(2024, 6, 11))[0].title == "本周项目复盘"
    assert manager.on(date(2024, 6, 17))[0].title == "每周同步"

    skipped_id = f"{series.id}@2024-06-24"
    assert manager.remove(skipped_id)
    assert manager.on(date(2024, 6, 24)) == []
    assert manager.get(series.id).repeat == "weekly"


def test_schedule_dialog_edits_a_single_recurring_occurrence(qapp, tmp_path):
    manager = ScheduleManager(tmp_path / "schedules.json")
    manager.add(title="周会", date="2024-06-03", time="09:00", repeat="weekly")
    occurrence_id = f"{manager.all()[0].id}@2024-06-10"
    from desktop_calendar.ui.dialogs.schedule import ScheduleDialog

    dialog = ScheduleDialog(manager, date(2024, 6, 10))
    dialog.select_schedule(occurrence_id)

    assert dialog._editing_schedule_id == occurrence_id
    dialog._title.setText("仅本周调整")
    dialog._save_edit()

    assert manager.on(date(2024, 6, 10))[0].title == "仅本周调整"
    assert manager.on(date(2024, 6, 17))[0].title == "周会"

    dialog.select_schedule(occurrence_id)
    dialog._edit_series()
    assert dialog._editing_schedule_id == manager.all()[0].id
    assert dialog._repeat.currentData() == "weekly"


def test_week_schedule_conflicts_and_free_time_slots(tmp_path):
    manager = ScheduleManager(tmp_path / "schedules.json")
    day = date(2024, 6, 10)
    first = manager.add(title="评审", date=day.isoformat(), time="09:00", duration_minutes=60)
    manager.add(title="同步", date=day.isoformat(), time="10:30", duration_minutes=30)

    assert [item.id for item in manager.conflicts(day, "09:30", 60)] == [first.id]
    assert manager.conflicts(day, "09:00", 60, exclude_id=first.id) == []
    assert manager.free_time_slots(day)[:2] == [("06:00", "09:00"), ("10:00", "10:30")]


def test_conflicts_include_adjacent_day_and_other_recurrence_occurrences(tmp_path):
    manager = ScheduleManager(tmp_path / "schedules.json")
    previous_day = date(2024, 6, 9)
    day = date(2024, 6, 10)
    late = manager.add(
        title="跨夜工作",
        date=previous_day.isoformat(),
        time="23:30",
        duration_minutes=90,
    )
    weekly = manager.add(title="周会", date=previous_day.isoformat(), time="09:00", repeat="weekly")

    assert manager.conflicts(day, "00:30", 30) == [late]
    weekly_occurrence = f"{weekly.id}@{previous_day.isoformat()}"
    assert manager.conflicts(date(2024, 6, 16), "09:00", 30, exclude_id=weekly_occurrence)


def test_schedule_manager_bulk_moves_and_copies_atomically(tmp_path):
    manager = ScheduleManager(tmp_path / "schedules.json")
    day = date(2024, 6, 10)
    target = date(2024, 6, 12)
    first = manager.add(title="评审", date=day.isoformat(), time="09:00")
    second = manager.add(title="同步", date=day.isoformat(), time="10:00")

    assert manager.move_to_date([first.id, second.id], target) == 2
    assert manager.on(day) == []
    assert {item.title for item in manager.on(target)} == {"评审", "同步"}
    copies = manager.copy_to_date([first.id, second.id], date(2024, 6, 13))
    assert len(copies) == 2
    assert all(item.repeat == "none" and not item.done for item in copies)
    assert {item.title for item in manager.on(date(2024, 6, 13))} == {"评审", "同步"}

    original = manager.all()

    def fail_save():
        raise OSError("disk unavailable")

    manager.save = fail_save
    try:
        manager.move_to_date([first.id], date(2024, 6, 14))
    except OSError:
        pass
    else:
        raise AssertionError("failed bulk writes should be reported")
    assert manager.all() == original


def test_schedule_dialog_bulk_move_updates_target_day(qapp, tmp_path, monkeypatch):
    manager = ScheduleManager(tmp_path / "schedules.json")
    day = date(2024, 6, 10)
    target = date(2024, 6, 12)
    manager.add(title="评审", date=day.isoformat(), time="09:00")
    manager.add(title="同步", date=day.isoformat(), time="10:00")
    from desktop_calendar.ui.dialogs.schedule import ScheduleDialog

    dialog = ScheduleDialog(manager, day)
    for row in range(2):
        dialog._table.selectionModel().select(
            dialog._table.model().index(row, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
    monkeypatch.setattr(dialog, "_choose_target_date", lambda _title: target)

    dialog._move_selected()

    assert dialog._date == target
    assert {item.title for item in manager.on(target)} == {"评审", "同步"}
    copied_to = date(2024, 6, 13)
    for row in range(dialog._table.rowCount()):
        dialog._table.selectionModel().select(
            dialog._table.model().index(row, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
    monkeypatch.setattr(dialog, "_choose_target_date", lambda _title: copied_to)

    dialog._copy_selected()

    assert dialog._date == copied_to
    assert {item.title for item in manager.on(copied_to)} == {"评审", "同步"}


def test_natural_schedule_dialog_previews_before_creating(qapp, tmp_path):
    manager = ScheduleManager(tmp_path / "schedules.json")
    dialog = NaturalScheduleDialog(manager, base_date=date(2025, 1, 1))

    dialog._input.setText("明天下午3点 客户复盘 提前30分钟提醒")

    assert dialog._save.isEnabled()
    assert "2025-01-02" in dialog._preview.text()
    assert "15:00" in dialog._preview.text()
    assert manager.all() == []
    dialog._create()
    created = manager.all()[0]
    assert (created.title, created.date, created.time, created.remind_minutes) == (
        "客户复盘",
        "2025-01-02",
        "15:00",
        30,
    )


def test_tasks_dialog_can_complete_subtasks(qapp, tmp_path):
    manager = TaskManager(tmp_path / "tasks.json")
    task = manager.add_task(title="发布版本", subtasks=[Subtask("check", "检查变更")])
    dialog = TasksDialog(manager)
    dialog._items.setCurrentRow(0)

    assert dialog._subtasks.count() == 1
    dialog._subtasks.item(0).setCheckState(Qt.CheckState.Checked)

    assert manager.get(task.id).subtasks[0].done
    assert dialog._stats.text() == "完成 0/1"
