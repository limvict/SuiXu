# coding: utf-8
"""完整数据备份 / 恢复：配置、日程、心情、专注、考勤与壁纸。"""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from ..config.manager import get_logger
from ..utils.paths import clear_readonly, get_app_data_dir, mark_readonly

logger = get_logger()

BACKUP_VERSION = 1
_DATA_FILES = (
    "config.json",
    "schedules.json",
    "tasks.json",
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


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    modified_at: datetime
    size_bytes: int
    files: tuple[str, ...]
    healthy: bool
    error: str = ""


@dataclass(frozen=True)
class RestoreFilePreview:
    name: str
    archive_size: int
    current_modified_at: datetime | None


@dataclass(frozen=True)
class DataTypePreview:
    file_name: str
    record_count: int
    current_modified_at: datetime | None


_DATA_TYPE_FILES = {
    "config": "config.json",
    "schedules": "schedules.json",
    "tasks": "tasks.json",
    "moods": "moods.json",
    "focus_log": "focus_log.json",
    "attendance": "attendance.json",
}


def _validate_data_file(path: Path, file_name: str) -> tuple[dict, int]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BackupFormatError(f"无法读取 JSON 数据：{error}") from error
    if not isinstance(raw, dict):
        raise BackupFormatError("数据文件根节点必须是对象")

    count = 0
    if file_name == "config.json":
        from ..config.manager.normalize import normalize_config

        raw = normalize_config(raw)
        count = len(raw)
    elif file_name == "schedules.json":
        from .schedule import Schedule

        items = raw.get("items")
        if not isinstance(items, list):
            raise BackupFormatError("日程文件缺少有效的 items 列表")
        try:
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("日程记录必须为对象")
                Schedule(**item)
        except (TypeError, ValueError) as error:
            raise BackupFormatError(f"日程数据无效：{error}") from error
        count = len(items)
    elif file_name == "tasks.json":
        from .tasks import Task, TaskList

        lists, tasks = raw.get("lists"), raw.get("tasks")
        if not isinstance(lists, list) or not isinstance(tasks, list):
            raise BackupFormatError("待办文件缺少有效的 lists 或 tasks 列表")
        try:
            parsed_lists = [TaskList(**item) for item in lists]
            list_ids = {item.id for item in parsed_lists}
            if len(list_ids) != len(parsed_lists):
                raise ValueError("待办清单 ID 重复")
            parsed_tasks = [Task(**item) for item in tasks]
            if any(item.list_id not in list_ids for item in parsed_tasks):
                raise ValueError("待办引用了不存在的清单")
            if len({item.id for item in parsed_tasks}) != len(parsed_tasks):
                raise ValueError("任务 ID 重复")
        except (TypeError, ValueError) as error:
            raise BackupFormatError(f"待办数据无效：{error}") from error
        count = len(lists) + len(tasks)
    elif file_name == "moods.json":
        from .mood import MOOD_CHOICES

        records = raw.get("records")
        if not isinstance(records, dict):
            raise BackupFormatError("心情文件缺少有效的 records 对象")
        try:
            for day, item in records.items():
                if date.fromisoformat(day).isoformat() != day or not isinstance(item, dict):
                    raise ValueError("日期或记录格式无效")
                if (
                    item.get("mood") not in MOOD_CHOICES
                    or not isinstance(item.get("note", ""), str)
                    or len(item.get("note", "")) > 200
                ):
                    raise ValueError("心情值或备注格式无效")
        except (TypeError, ValueError) as error:
            raise BackupFormatError(f"心情数据无效：{error}") from error
        count = len(records)
    elif file_name == "focus_log.json":
        from .focus_log import FocusRecord, _normalize_started_at

        records = raw.get("records")
        if not isinstance(records, list):
            raise BackupFormatError("专注文件缺少有效的 records 列表")
        try:
            for item in records:
                if not isinstance(item, dict):
                    raise ValueError("专注记录必须为对象")
                payload = dict(item)
                payload["started_at"] = _normalize_started_at(payload.get("started_at"))[0]
                FocusRecord(**payload)
        except (TypeError, ValueError) as error:
            raise BackupFormatError(f"专注数据无效：{error}") from error
        count = len(records)
    elif file_name == "attendance.json":
        from .attendance.rules import _parse_hm

        records = raw.get("records")
        if not isinstance(records, dict):
            raise BackupFormatError("考勤文件缺少有效的 records 对象")
        try:
            for day, item in records.items():
                if date.fromisoformat(day).isoformat() != day or not isinstance(item, dict):
                    raise ValueError("日期或记录格式无效")
                times = (item.get("in"), item.get("out"))
                if any(value is not None and _parse_hm(value) is None for value in times):
                    raise ValueError("打卡时间必须为 HH:MM")
                if all(value is None for value in times):
                    raise ValueError("记录至少需要一个有效打卡时间")
        except (TypeError, ValueError) as error:
            raise BackupFormatError(f"考勤数据无效：{error}") from error
        count = len(records)
    else:
        raise ValueError(f"不支持的数据类型：{file_name}")
    return raw, count


def preview_data_file(source: str, data_type: str, data_dir: str | None = None) -> DataTypePreview:
    """验证单一类型 JSON 并展示记录数和当前文件修改时间。"""
    try:
        file_name = _DATA_TYPE_FILES[data_type]
    except KeyError as error:
        raise ValueError(f"不支持的数据类型：{data_type}") from error
    path = Path(source)
    _, count = _validate_data_file(path, file_name)
    current = Path(data_dir or get_app_data_dir()) / file_name
    modified = datetime.fromtimestamp(current.stat().st_mtime) if current.is_file() else None
    return DataTypePreview(file_name, count, modified)


def export_data_file(data_type: str, target: str, data_dir: str | None = None) -> tuple[int, Path]:
    """验证并原子导出一种 JSON 数据文件。"""
    try:
        file_name = _DATA_TYPE_FILES[data_type]
    except KeyError as error:
        raise ValueError(f"不支持的数据类型：{data_type}") from error
    source = Path(data_dir or get_app_data_dir()) / file_name
    _, count = _validate_data_file(source, file_name)
    destination = Path(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix="data-export-", suffix=".tmp", delete=False
        ) as temp:
            temp.write(source.read_bytes())
            temp_path = Path(temp.name)
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
    return count, destination


def import_data_file(data_type: str, source: str, data_dir: str | None = None) -> tuple[int, Path]:
    """校验并替换单一类型数据；替换前创建完整安全快照。"""
    try:
        file_name = _DATA_TYPE_FILES[data_type]
    except KeyError as error:
        raise ValueError(f"不支持的数据类型：{data_type}") from error
    source_path = Path(source)
    data_path = Path(data_dir or get_app_data_dir())
    _, count = _validate_data_file(source_path, file_name)
    data_path.mkdir(parents=True, exist_ok=True)
    safety_path = data_path / (
        f"backup-before-import-{data_type}-{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    )
    try:
        create_backup(str(safety_path), data_dir=str(data_path))
    except OSError as error:
        raise BackupWriteError(f"创建导入前快照失败：{error}") from error

    destination = data_path / file_name
    temp_path = None
    try:
        if destination.exists():
            clear_readonly(str(destination))
        with tempfile.NamedTemporaryFile(
            dir=data_path, prefix="data-import-", suffix=".tmp", delete=False
        ) as temp:
            temp.write(source_path.read_bytes())
            temp_path = Path(temp.name)
        os.replace(temp_path, destination)
        temp_path = None
        mark_readonly(str(destination))
    except OSError as error:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
        raise BackupWriteError(f"导入 {file_name} 失败：{error}") from error
    return count, safety_path


def list_auto_backups(data_dir: str | None = None) -> list[BackupInfo]:
    """列出自动备份并检查 ZIP、manifest 与数据项可读性。"""
    backup_dir = Path(data_dir or get_app_data_dir()) / _AUTO_BACKUP_DIR
    result = []
    for path in sorted(backup_dir.glob(f"{_AUTO_BACKUP_PREFIX}*.zip"), reverse=True):
        try:
            stat = path.stat()
        except OSError:
            logger.warning("读取自动备份文件状态失败: %s", path, exc_info=True)
            continue
        try:
            with zipfile.ZipFile(path) as archive:
                manifest = _read_manifest(archive)
                names = manifest["files"]
                if (
                    not names
                    or any(not isinstance(name, str) or not _allowed_name(name) for name in names)
                    or any(name not in archive.namelist() for name in names)
                ):
                    raise BackupFormatError("备份清单无效或数据文件缺失")
                damaged = archive.testzip()
                if damaged:
                    raise BackupFormatError(f"文件校验失败：{damaged}")
            result.append(
                BackupInfo(
                    path,
                    datetime.fromtimestamp(stat.st_mtime),
                    stat.st_size,
                    tuple(names),
                    True,
                )
            )
        except (OSError, zipfile.BadZipFile, BackupFormatError) as error:
            result.append(
                BackupInfo(
                    path,
                    datetime.fromtimestamp(stat.st_mtime),
                    stat.st_size,
                    (),
                    False,
                    str(error),
                )
            )
    return result


def preview_restore(source: str, data_dir: str | None = None) -> list[RestoreFilePreview]:
    """校验备份并显示将覆盖文件的当前修改时间和备份内体积。"""
    target_dir = Path(data_dir or get_app_data_dir())
    try:
        archive = zipfile.ZipFile(source)
    except (OSError, zipfile.BadZipFile) as error:
        raise BackupFormatError("无法读取备份文件") from error
    with archive:
        manifest = _read_manifest(archive)
        names = [name for name in manifest["files"] if isinstance(name, str)]
        if not names or any(not _allowed_name(name) for name in names):
            raise BackupFormatError("备份包含不支持的文件")
        damaged = archive.testzip()
        if damaged:
            raise BackupFormatError(f"文件校验失败：{damaged}")
        previews = []
        for name in names:
            try:
                info = archive.getinfo(name)
                archive.read(name)
            except (KeyError, OSError, zipfile.BadZipFile) as error:
                raise BackupFormatError(f"备份文件无法读取：{name}") from error
            current = target_dir / os.path.basename(name)
            modified = (
                datetime.fromtimestamp(current.stat().st_mtime) if current.is_file() else None
            )
            previews.append(RestoreFilePreview(name, info.file_size, modified))
        return previews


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
