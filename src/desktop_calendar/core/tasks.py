# coding: utf-8
"""本地待办清单、任务与子任务模型。"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from ..config.manager import atomic_write_json
from ..utils.logging_setup import get_logger
from ..utils.paths import get_app_data_dir

_log = get_logger()
_PRIORITIES = {"low", "normal", "high"}
_TASKS_FILE = "tasks.json"


@dataclass
class Subtask:
    id: str
    title: str
    done: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("子任务 ID 无效")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("子任务标题不能为空")
        self.title = self.title.strip()
        if not isinstance(self.done, bool):
            raise ValueError("子任务状态必须为布尔值")


@dataclass
class Task:
    id: str
    title: str
    list_id: str
    description: str = ""
    priority: str = "normal"
    tags: list[str] = field(default_factory=list)
    subtasks: list[Subtask] = field(default_factory=list)
    done: bool = False
    due_date: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("任务 ID 无效")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("任务标题不能为空")
        self.title = self.title.strip()
        if self.priority not in _PRIORITIES:
            raise ValueError("不支持的任务优先级")
        if not isinstance(self.list_id, str) or not self.list_id:
            raise ValueError("任务清单无效")
        if not isinstance(self.description, str) or not isinstance(self.done, bool):
            raise ValueError("任务字段格式无效")
        if not isinstance(self.due_date, str):
            raise ValueError("任务截止日期格式无效")
        if self.due_date:
            try:
                parsed_due_date = date.fromisoformat(self.due_date)
            except ValueError as error:
                raise ValueError("任务截止日期必须为 YYYY-MM-DD") from error
            if parsed_due_date.isoformat() != self.due_date:
                raise ValueError("任务截止日期必须为 YYYY-MM-DD")
        if not isinstance(self.tags, list) or any(
            not isinstance(tag, str) or not tag.strip() for tag in self.tags
        ):
            raise ValueError("任务标签格式无效")
        self.tags = list(dict.fromkeys(tag.strip().lstrip("#") for tag in self.tags))
        if not isinstance(self.subtasks, list):
            raise ValueError("子任务列表格式无效")
        self.subtasks = [
            item if isinstance(item, Subtask) else Subtask(**item) for item in self.subtasks
        ]
        if len({item.id for item in self.subtasks}) != len(self.subtasks):
            raise ValueError("子任务 ID 不能重复")


@dataclass
class TaskList:
    id: str
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("清单 ID 无效")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("清单名称不能为空")
        self.name = self.name.strip()


class TaskManager:
    """JSON 持久化的个人任务数据。"""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or (Path(get_app_data_dir()) / _TASKS_FILE)
        self._lists: dict[str, TaskList] = {}
        self._tasks: dict[str, Task] = {}
        self.load()

    def _ensure_inbox(self) -> None:
        if not self._lists:
            self._lists["inbox"] = TaskList("inbox", "收集箱")

    def load(self) -> None:
        self._lists.clear()
        self._tasks.clear()
        if not self._path.exists():
            self._ensure_inbox()
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            _log.exception("加载待办数据失败: %s", self._path)
            self._backup_invalid_file()
            self._ensure_inbox()
            return
        if (
            not isinstance(raw, dict)
            or not isinstance(raw.get("lists", []), list)
            or not isinstance(raw.get("tasks", []), list)
        ):
            _log.error("待办数据结构异常: %s", self._path)
            self._backup_invalid_file()
            self._ensure_inbox()
            return
        for item in raw.get("lists", []):
            if not isinstance(item, dict):
                _log.warning("跳过无效待办清单记录: %r", item)
                continue
            try:
                task_list = TaskList(**item)
            except (TypeError, ValueError):
                _log.warning("跳过无效待办清单记录: %r", item, exc_info=True)
                continue
            self._lists[task_list.id] = task_list
        for item in raw.get("tasks", []):
            if not isinstance(item, dict):
                _log.warning("跳过无效待办记录: %r", item)
                continue
            try:
                task = Task(**item)
            except (TypeError, ValueError):
                _log.warning("跳过无效待办记录 id=%r", item.get("id"), exc_info=True)
                continue
            self._tasks[task.id] = task
        self._ensure_inbox()
        for task_id, task in list(self._tasks.items()):
            if task.list_id not in self._lists:
                _log.warning("跳过引用不存在清单的任务 id=%s", task_id)
                del self._tasks[task_id]

    def _backup_invalid_file(self) -> None:
        try:
            self._path.with_suffix(".json.bak").write_bytes(self._path.read_bytes())
        except OSError:
            _log.exception("备份损坏待办数据失败: %s", self._path)

    def save(self) -> None:
        payload = {
            "version": 1,
            "lists": [asdict(item) for item in self._lists.values()],
            "tasks": [asdict(item) for item in self._tasks.values()],
        }
        atomic_write_json(str(self._path), payload, protect=True)

    def lists(self) -> list[TaskList]:
        return list(self._lists.values())

    def tasks(self, list_id: str | None = None) -> list[Task]:
        tasks = [
            item for item in self._tasks.values() if list_id is None or item.list_id == list_id
        ]
        return sorted(
            tasks,
            key=lambda item: (
                item.done,
                -{"low": 0, "normal": 1, "high": 2}[item.priority],
                item.title.casefold(),
            ),
        )

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def add_list(self, name: str) -> TaskList:
        task_list = TaskList(uuid.uuid4().hex[:12], name)
        self._lists[task_list.id] = task_list
        try:
            self.save()
        except Exception:
            del self._lists[task_list.id]
            raise
        return task_list

    def add_task(self, *, title: str, list_id: str = "inbox", **fields) -> Task:
        if list_id not in self._lists:
            raise ValueError("清单不存在")
        task = Task(id=uuid.uuid4().hex[:12], title=title, list_id=list_id, **fields)
        self._tasks[task.id] = task
        try:
            self.save()
        except Exception:
            del self._tasks[task.id]
            raise
        return task

    def update_task(self, task_id: str, **changes) -> Task | None:
        current = self._tasks.get(task_id)
        if current is None:
            return None
        values = asdict(current)
        values.update(
            {key: value for key, value in changes.items() if key in values and key != "id"}
        )
        updated = Task(**values)
        if updated.list_id not in self._lists:
            raise ValueError("清单不存在")
        self._tasks[task_id] = updated
        try:
            self.save()
        except Exception:
            self._tasks[task_id] = current
            raise
        return updated

    def remove_task(self, task_id: str) -> bool:
        task = self._tasks.pop(task_id, None)
        if task is None:
            return False
        try:
            self.save()
        except Exception:
            self._tasks[task_id] = task
            raise
        return True

    def toggle_done(self, task_id: str) -> bool:
        task = self._tasks.get(task_id)
        if task is None:
            return False
        task.done = not task.done
        try:
            self.save()
        except Exception:
            task.done = not task.done
            raise
        return task.done

    def toggle_subtask(self, task_id: str, subtask_id: str) -> bool:
        task = self._tasks.get(task_id)
        if task is None:
            return False
        item = next((entry for entry in task.subtasks if entry.id == subtask_id), None)
        if item is None:
            return False
        item.done = not item.done
        try:
            self.save()
        except Exception:
            item.done = not item.done
            raise
        return item.done

    def completion_stats(self, list_id: str | None = None) -> tuple[int, int]:
        tasks = [
            item for item in self._tasks.values() if list_id is None or item.list_id == list_id
        ]
        return sum(item.done for item in tasks), len(tasks)
