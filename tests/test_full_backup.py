# coding: utf-8
"""完整备份 / 恢复：文件覆盖、快照与格式错误。"""

import zipfile
from datetime import date

import pytest

from desktop_calendar.core import full_backup


def test_full_backup_and_restore_roundtrip(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text('{"theme_name": "light"}', encoding="utf-8")
    (data_dir / "schedules.json").write_text('{"items": []}', encoding="utf-8")
    (data_dir / "moods.json").write_text('{"records": {}}', encoding="utf-8")
    (data_dir / "calendar-wallpaper-abc.png").write_bytes(b"wallpaper")
    monkeypatch.setattr(full_backup, "get_app_data_dir", lambda: str(data_dir))

    target = tmp_path / "backup.zip"
    count, actual = full_backup.create_backup(str(target))
    assert actual == target
    assert count == 4
    assert zipfile.is_zipfile(target)

    (data_dir / "config.json").write_text('{"theme_name": "dark"}', encoding="utf-8")
    restored, safety = full_backup.restore_backup(str(target))
    assert restored == 4
    assert safety.exists()
    assert "light" in (data_dir / "config.json").read_text(encoding="utf-8")
    assert (data_dir / "calendar-wallpaper-abc.png").read_bytes() == b"wallpaper"


def test_restore_rejects_non_backup_zip(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(full_backup, "get_app_data_dir", lambda: str(data_dir))
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("config.json", "{}")
    with pytest.raises(full_backup.BackupFormatError):
        full_backup.restore_backup(str(bad))


def test_auto_backup_daily_and_prunes_old_files(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text('{"theme_name": "light"}', encoding="utf-8")

    first = full_backup.auto_backup(data_dir=str(data_dir), today=date(2026, 1, 1), keep=2)
    assert first is not None and first.exists()
    assert full_backup.auto_backup(data_dir=str(data_dir), today=date(2026, 1, 1), keep=2) is None
    full_backup.auto_backup(data_dir=str(data_dir), today=date(2026, 1, 2), keep=2)
    full_backup.auto_backup(data_dir=str(data_dir), today=date(2026, 1, 3), keep=2)

    backups = sorted((data_dir / "backups").glob("auto-backup-*.zip"))
    assert len(backups) == 2
    assert all("20260101" not in backup.name for backup in backups)
    assert any("20260103" in backup.name for backup in backups)


def test_verify_data_files_reports_broken_json(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text("{}", encoding="utf-8")
    (data_dir / "schedules.json").write_text("not json", encoding="utf-8")
    assert full_backup.verify_data_files(str(data_dir)) == ["schedules.json"]
