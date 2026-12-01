# coding: utf-8
"""完整数据备份 / 恢复：配置、日程、心情、专注、考勤与壁纸。"""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

from ..config.manager import get_logger
from ..utils.paths import clear_readonly, get_app_data_dir, mark_readonly

logger = get_logger()

BACKUP_VERSION = 1
_DATA_FILES = (
    "config.json",
    "schedules.json",
    "moods.json",
    "focus_log.json",
    "attendance.json",
)
_WALLPAPER_PREFIX = "calendar-wallpaper-"
_MANIFEST = "manifest.json"
_AUTO_BACKUP_DIR = "backups"
_AUTO_BACKUP_PREFIX = "auto-backup-"
_AUTO_BACKUP_KEEP = 7


class BackupFormatError(ValueError):
    """不是本应用的完整备份文件。"""


class BackupWriteError(OSError):
    """写入恢复数据失败。"""


def create_backup(
    target: str, data_dir: str | None = None, *, include_wallpapers: bool = True
) -> tuple[int, Path]:
    """把已知数据文件和壁纸打包为 zip，返回 (文件数, 实际路径)。"""
    source_dir = Path(data_dir or get_app_data_dir())
    target_path = Path(target)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    files: list[str] = []
    for name in _DATA_FILES:
        path = source_dir / name
        if path.is_file():
            files.append(name)
    wallpapers = []
    if include_wallpapers:
        wallpapers = sorted(
            path.name for path in source_dir.glob(f"{_WALLPAPER_PREFIX}*") if path.is_file()
        )
    files.extend(wallpapers)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=target_path.parent, prefix="full-backup-", suffix=".tmp", delete=False
        ) as temp:
            temp_path = Path(temp.name)
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                archive.write(source_dir / name, arcname=name)
            manifest = {
                "version": BACKUP_VERSION,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "files": files,
            }
            archive.writestr(_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
        os.replace(temp_path, target_path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
    return len(files), target_path


def auto_backup(
    data_dir: str | None = None,
    *,
    keep: int = _AUTO_BACKUP_KEEP,
    today: date | None = None,
) -> Path | None:
    """每天最多生成一次自动备份，并只保留最近 keep 份。"""
    source_dir = Path(data_dir or get_app_data_dir())
    backup_dir = source_dir / _AUTO_BACKUP_DIR
    backup_dir.mkdir(parents=True, exist_ok=True)
    day = today or date.today()
    prefix = f"{_AUTO_BACKUP_PREFIX}{day.strftime('%Y%m%d')}"
    if any(backup_dir.glob(f"{prefix}*.zip")):
        return None
    target = (
        backup_dir / f"{_AUTO_BACKUP_PREFIX}{day.strftime('%Y%m%d')}-{datetime.now():%H%M%S}.zip"
    )
    create_backup(str(target), data_dir=str(source_dir), include_wallpapers=False)
    backups = sorted(backup_dir.glob(f"{_AUTO_BACKUP_PREFIX}*.zip"))
    for old in backups[: -max(1, keep)]:
        try:
            old.unlink()
        except OSError:
            logger.warning("清理旧自动备份失败: %s", old, exc_info=True)
    return target


def verify_data_files(data_dir: str | None = None) -> list[str]:
    """检查已知 JSON 数据文件是否可解析，返回异常文件名。"""
    source_dir = Path(data_dir or get_app_data_dir())
    broken = []
    for name in _DATA_FILES:
        path = source_dir / name
        if not path.is_file():
            continue
        try:
            with path.open(encoding="utf-8") as file:
                json.load(file)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            broken.append(name)
            logger.warning("数据文件损坏: %s", path, exc_info=True)
    return broken


def _read_manifest(archive: zipfile.ZipFile) -> dict:
    try:
        data = json.loads(archive.read(_MANIFEST).decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise BackupFormatError("备份缺少有效的 manifest.json") from error
    if not isinstance(data, dict) or not isinstance(data.get("version"), int):
        raise BackupFormatError("备份 manifest 格式无效")
    if data["version"] > BACKUP_VERSION:
        raise BackupFormatError("备份来自更新的版本，无法恢复")
    if not isinstance(data.get("files"), list):
        raise BackupFormatError("备份文件列表无效")
    return data


def _allowed_name(name: str) -> bool:
    if name in _DATA_FILES:
        return True
    base = os.path.basename(name)
    return name == base and base.startswith(_WALLPAPER_PREFIX) and base != "" and ".." not in base


def restore_backup(source: str, data_dir: str | None = None) -> tuple[int, Path]:
    """校验并覆盖数据；返回 (恢复文件数, 恢复前自动备份路径)。"""
    target_dir = Path(data_dir or get_app_data_dir())
    source_path = Path(source)
    try:
        archive = zipfile.ZipFile(source_path)
    except (OSError, zipfile.BadZipFile) as error:
        raise BackupFormatError("无法读取备份文件") from error

    with archive:
        manifest = _read_manifest(archive)
        names = [name for name in manifest["files"] if isinstance(name, str)]
        if not names or any(not _allowed_name(name) for name in names):
            raise BackupFormatError("备份包含不支持的文件")
        safety_path = target_dir / (
            f"backup-before-restore-{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        )
        try:
            create_backup(str(safety_path), data_dir=str(target_dir))
        except OSError as error:
            raise BackupWriteError(f"创建恢复前备份失败: {error}") from error

        for name in names:
            target = target_dir / os.path.basename(name)
            temp_path = None
            try:
                payload = archive.read(name)
                if target.exists():
                    clear_readonly(str(target))
                with tempfile.NamedTemporaryFile(
                    dir=target_dir, prefix="restore-", suffix=".tmp", delete=False
                ) as temp:
                    temp.write(payload)
                    temp_path = Path(temp.name)
                os.replace(temp_path, target)
                temp_path = None
                mark_readonly(str(target))
            except (KeyError, OSError) as error:
                if temp_path is not None:
                    try:
                        temp_path.unlink()
                    except FileNotFoundError:
                        pass
                raise BackupWriteError(f"写入 {os.path.basename(name)} 失败: {error}") from error
    return len(names), safety_path
