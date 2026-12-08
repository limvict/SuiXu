"""日程 / 待办：数据模型与持久化管理（不依赖 Qt）。"""

from __future__ import annotations

import json
import re
import uuid
from calendar import monthrange
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from ..config.constants import SCHEDULE_FILE_NAME
from ..config.manager import atomic_write_json
from ..utils.datetime_format import DATE_FORMAT, DATETIME_FORMAT, TIME_FORMAT, format_date
from ..utils.logging_setup import get_logger
from ..utils.paths import get_app_data_dir

_log = get_logger()

_REPEAT_NONE, _REPEAT_DAILY, _REPEAT_WEEKLY, _REPEAT_MONTHLY, _REPEAT_YEARLY = (
    "none",
    "daily",
    "weekly",
    "monthly",
    "yearly",
)
REPEAT_CHOICES = (_REPEAT_NONE, _REPEAT_DAILY, _REPEAT_WEEKLY, _REPEAT_MONTHLY, _REPEAT_YEARLY)
_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass
class Schedule:
    id: str
    title: str
    date: str  # "YYYY-MM-DD"，重复日程为首次发生日
    time: str = ""  # "HH:MM"，空表示全天
    duration_minutes: int = 60
    note: str = ""
    repeat: str = _REPEAT_NONE
    done: bool = False  # 仅对非重复日程有意义
    remind_minutes: int = 0  # 0 = 不提醒；提前 N 分钟
    color: str = ""  # "#RRGGBB"，空 = 默认色
    snoozed_until: str = ""  # ISO 时间，非空表示正在 snooze
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    exceptions: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("日程标题不能为空")
        try:
            parsed_date = datetime.strptime(self.date, DATE_FORMAT).date()
        except (TypeError, ValueError) as error:
            raise ValueError("日程日期必须为 YYYY-MM-DD") from error
        if format_date(parsed_date) != self.date:
            raise ValueError("日程日期必须为 YYYY-MM-DD")
        if self.time:
            try:
                parsed_time = datetime.strptime(self.time, TIME_FORMAT).time()
            except (TypeError, ValueError) as error:
                raise ValueError("日程时间必须为 HH:MM") from error
            if f"{parsed_time.hour:02d}:{parsed_time.minute:02d}" != self.time:
                raise ValueError("日程时间必须为 HH:MM")
        if (
            not isinstance(self.duration_minutes, int)
            or isinstance(self.duration_minutes, bool)
            or not 15 <= self.duration_minutes <= 24 * 60
        ):
            raise ValueError("日程时长必须在 15–1440 分钟之间")
        if self.repeat not in REPEAT_CHOICES:
            raise ValueError(f"不支持的重复规则: {self.repeat!r}")
        if (
            not isinstance(self.remind_minutes, int)
            or isinstance(self.remind_minutes, bool)
            or self.remind_minutes < 0
        ):
            raise ValueError("提前提醒分钟数必须为非负整数")
        if not isinstance(self.color, str) or (self.color and not _COLOR_RE.fullmatch(self.color)):
            raise ValueError("日程颜色必须为 #RRGGBB 格式")
        if not isinstance(self.snoozed_until, str):
            raise ValueError("snoozed_until 必须为 ISO 时间")
        if self.snoozed_until:
            try:
                datetime.fromisoformat(self.snoozed_until)
            except ValueError as error:
                raise ValueError("snoozed_until 必须为 ISO 时间") from error
        if not isinstance(self.exceptions, dict):
            raise ValueError("重复日程例外格式无效")
        normalized_exceptions = {}
        allowed = {
            "title",
            "date",
            "time",
            "duration_minutes",
            "note",
            "remind_minutes",
            "color",
            "snoozed_until",
        }
        for day_text, override in self.exceptions.items():
            try:
                exception_day = datetime.strptime(day_text, DATE_FORMAT).date()
            except (TypeError, ValueError) as error:
                raise ValueError("重复日程例外日期无效") from error
            if format_date(exception_day) != day_text or not isinstance(override, dict):
                raise ValueError("重复日程例外格式无效")
            if override.get("cancelled") is True:
                normalized_exceptions[day_text] = {"cancelled": True}
                continue
            if any(key not in allowed for key in override):
                raise ValueError("重复日程例外包含不支持的字段")
            candidate = asdict(self)
            candidate["exceptions"] = {}
            candidate["id"] = f"{self.id}@{day_text}"
            candidate.update(override)
            candidate["repeat"] = "none"
            candidate["done"] = False
            Schedule(**candidate)
            normalized_exceptions[day_text] = dict(override)
        self.exceptions = normalized_exceptions

    @property
    def start(self) -> datetime | None:
        if not self.time:
            return None
        return datetime.strptime(f"{self.date} {self.time}", DATETIME_FORMAT)

    @property
    def end_time(self) -> str:
        """结束时间（分钟精度，跨天时收敛到 23:59，视图另有截断）。"""
        if not self.time:
            return ""
        try:
            hour, minute = (int(part) for part in self.time.split(":", 1))
        except (ValueError, AttributeError):
            return ""
        end = min(23 * 60 + 59, hour * 60 + minute + self.duration_minutes)
        return f"{end // 60:02d}:{end % 60:02d}"

    @property
    def time_range(self) -> str:
        if not self.time:
            return "全天"
        return f"{self.time}–{self.end_time}"

    def occurs_on(self, day: date) -> bool:
        if day.isoformat() in self.exceptions:
            return False
        base = datetime.strptime(self.date, DATE_FORMAT).date()
        if day < base:
            return False
        if self.repeat == _REPEAT_NONE:
            return day == base
        if self.repeat == _REPEAT_DAILY:
            return True
        if self.repeat == _REPEAT_WEEKLY:
            return day.weekday() == base.weekday()
        if self.repeat == _REPEAT_MONTHLY:
            return day.day == min(base.day, monthrange(day.year, day.month)[1])
        if self.repeat == _REPEAT_YEARLY:
            if day.month != base.month:
                return False
            return day.day == min(base.day, monthrange(day.year, day.month)[1])
        return False


class ScheduleManager:
    """读写 schedules.json；线程内使用，Qt 侧调用即可。"""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or (Path(get_app_data_dir()) / SCHEDULE_FILE_NAME)
        self._items: dict[str, Schedule] = {}
        self._sorted_cache: list[Schedule] | None = None
        self.load()

    def _invalidate_cache(self) -> None:
        self._sorted_cache = None

    # ---- 持久化（不变）----
    def load(self) -> None:
        self._items.clear()
        self._invalidate_cache()
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            self._items.clear()
            _log.exception("加载日程失败，已备份为 .bak")
            try:
                self._path.with_suffix(".json.bak").write_bytes(self._path.read_bytes())
            except OSError:
                _log.exception("备份损坏日程文件失败: %s", self._path)
            return
        if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
            self._items.clear()
            _log.error("日程文件结构异常: %s", self._path)
            return
        for d in raw["items"]:
            if not isinstance(d, dict):
                _log.warning("跳过无效日程记录: %r", d)
                continue
            # 兼容旧文件（缺少 color / snoozed_until 时用默认值）
            d.setdefault("color", "")
            d.setdefault("snoozed_until", "")
            try:
                s = Schedule(**d)
            except (TypeError, ValueError):
                _log.warning("跳过无效日程记录 id=%r", d.get("id"), exc_info=True)
                continue
            self._items[s.id] = s

    def save(self) -> None:
        payload = {"version": 2, "items": [asdict(s) for s in self._items.values()]}
        # 与其他数据文件一致：写完后置只读，用户不能手改，程序下次写入前自动解锁
        atomic_write_json(str(self._path), payload, protect=True)

    # ---- CRUD（不变）----
    def add(self, **kwargs) -> Schedule:
        kwargs.setdefault("id", uuid.uuid4().hex[:12])
        s = Schedule(**kwargs)
        self._items[s.id] = s
        try:
            self.save()
        except Exception:
            self._items.pop(s.id, None)
            raise
        self._invalidate_cache()
        return s

    def add_many(self, items: list[dict]) -> list[Schedule]:
        """校验并一次写入多条日程；保存失败时不保留任何新增项。"""
        candidates = [Schedule(**{**item, "id": uuid.uuid4().hex[:12]}) for item in items]
        if not candidates:
            return []
        previous = dict(self._items)
        staged = dict(self._items)
        for item in candidates:
            staged[item.id] = item
        self._items = staged
        try:
            self.save()
        except Exception:
            self._items = previous
            raise
        self._invalidate_cache()
        return candidates

    def update(self, schedule_id: str, **changes) -> Schedule | None:
        occurrence = self._occurrence_parts(schedule_id)
        if occurrence is not None:
            base, occurrence_day = occurrence
            current = self.get(schedule_id)
            if current is None:
                return None
            candidate = asdict(current)
            candidate.update({k: v for k, v in changes.items() if k in candidate and k != "id"})
            candidate["id"] = schedule_id
            candidate["repeat"] = "none"
            candidate["exceptions"] = {}
            updated = Schedule(**candidate)
            exceptions = dict(base.exceptions)
            override = dict(exceptions.get(occurrence_day.isoformat(), {}))
            for key in (
                "title",
                "date",
                "time",
                "duration_minutes",
                "note",
                "remind_minutes",
                "color",
                "snoozed_until",
            ):
                if key in changes:
                    override[key] = getattr(updated, key)
            exceptions[occurrence_day.isoformat()] = override
            return self._save_exceptions(base, exceptions)
        s = self._items.get(schedule_id)
        if s is None:
            return None
        previous = asdict(s)
        candidate = dict(previous)
        candidate.update({k: v for k, v in changes.items() if k in candidate and k != "id"})
        updated = Schedule(**candidate)
        self._items[schedule_id] = updated
        try:
            self.save()
        except Exception:
            self._items[schedule_id] = s
            raise
        self._invalidate_cache()
        return updated

    def remove(self, schedule_id: str) -> bool:
        occurrence = self._occurrence_parts(schedule_id)
        if occurrence is not None:
            base, occurrence_day = occurrence
            exceptions = dict(base.exceptions)
            exceptions[occurrence_day.isoformat()] = {"cancelled": True}
            self._save_exceptions(base, exceptions)
            return True
        item = self._items.pop(schedule_id, None)
        if item is None:
            return False
        try:
            self.save()
        except Exception:
            self._items[schedule_id] = item
            raise
        self._invalidate_cache()
        return True

    def move_to_date(self, schedule_ids: list[str], target_date: date) -> int:
        """把选中的日程/重复实例整体移动到同一天，并以一次写入提交。"""
        if not isinstance(target_date, date):
            raise ValueError("目标日期无效")
        selected = list(dict.fromkeys(schedule_ids))
        if not selected:
            return 0
        previous = dict(self._items)
        staged: dict[str, Schedule] = {}
        for schedule_id in selected:
            occurrence = self._occurrence_parts(schedule_id)
            if occurrence is not None:
                original_base, occurrence_day = occurrence
                base = staged.get(original_base.id, original_base)
                item = self.get(schedule_id)
                override = dict(base.exceptions.get(occurrence_day.isoformat(), {}))
                for key in (
                    "title",
                    "time",
                    "duration_minutes",
                    "note",
                    "remind_minutes",
                    "color",
                    "snoozed_until",
                ):
                    override[key] = getattr(item, key)
                override["date"] = target_date.isoformat()
                exceptions = dict(base.exceptions)
                exceptions[occurrence_day.isoformat()] = override
                staged[base.id] = Schedule(**{**asdict(base), "exceptions": exceptions})
                continue
            item = self._items.get(schedule_id)
            if item is None:
                raise ValueError(f"日程不存在: {schedule_id}")
            staged[schedule_id] = Schedule(**{**asdict(item), "date": target_date.isoformat()})
        self._items.update(staged)
        try:
            self.save()
        except Exception:
            self._items = previous
            raise
        self._invalidate_cache()
        return len(selected)

    def copy_to_date(self, schedule_ids: list[str], target_date: date) -> list[Schedule]:
        """把选中的日程实例复制到目标日期，副本作为独立的一次性日程。"""
        if not isinstance(target_date, date):
            raise ValueError("目标日期无效")
        selected = list(dict.fromkeys(schedule_ids))
        sources = []
        for schedule_id in selected:
            item = self.get(schedule_id)
            if item is None:
                raise ValueError(f"日程不存在: {schedule_id}")
            sources.append(item)
        copies = [
            Schedule(
                **{
                    **asdict(item),
                    "id": uuid.uuid4().hex[:12],
                    "date": target_date.isoformat(),
                    "repeat": "none",
                    "done": False,
                    "snoozed_until": "",
                    "exceptions": {},
                }
            )
            for item in sources
        ]
        if not copies:
            return []
        previous = dict(self._items)
        self._items.update({item.id: item for item in copies})
        try:
            self.save()
        except Exception:
            self._items = previous
            raise
        self._invalidate_cache()
        return copies

    def toggle_done(self, schedule_id: str) -> bool:
        s = self._items.get(schedule_id)
        if s is None or s.repeat != _REPEAT_NONE:
            return False
        s.done = not s.done
        try:
            self.save()
        except Exception:
            s.done = not s.done
            raise
        return s.done

    @staticmethod
    def is_occurrence_id(schedule_id: str) -> bool:
        return "@" in schedule_id

    def _occurrence_parts(self, schedule_id: str):
        if not self.is_occurrence_id(schedule_id):
            return None
        base_id, day_text = schedule_id.rsplit("@", 1)
        base = self._items.get(base_id)
        try:
            occurrence_day = date.fromisoformat(day_text)
        except ValueError:
            return None
        if base is None or base.repeat == "none":
            return None
        if not base.occurs_on(occurrence_day) and day_text not in base.exceptions:
            return None
        if base.exceptions.get(day_text, {}).get("cancelled"):
            return None
        return base, occurrence_day

    def _occurrence(self, base: Schedule, source_day: date, override: dict | None = None):
        if override is not None and override.get("cancelled"):
            return None
        values = asdict(base)
        values["exceptions"] = {}
        values["id"] = f"{base.id}@{source_day.isoformat()}"
        values["date"] = source_day.isoformat()
        values["repeat"] = "none"
        values["done"] = False
        if override:
            values.update(override)
        return Schedule(**values)

    def _save_exceptions(self, base: Schedule, exceptions: dict[str, dict]) -> Schedule:
        updated = Schedule(**{**asdict(base), "exceptions": exceptions})
        self._items[base.id] = updated
        try:
            self.save()
        except Exception:
            self._items[base.id] = base
            raise
        self._invalidate_cache()
        return updated

    # ---- 查询 ----
    def all(self) -> list[Schedule]:
        if self._sorted_cache is None:
            self._sorted_cache = sorted(
                self._items.values(), key=lambda s: (s.date, s.time or "99:99")
            )
        return list(self._sorted_cache)

    def get(self, schedule_id: str) -> Schedule | None:
        occurrence = self._occurrence_parts(schedule_id)
        if occurrence is not None:
            base, occurrence_day = occurrence
            return self._occurrence(
                base, occurrence_day, base.exceptions.get(occurrence_day.isoformat())
            )
        return self._items.get(schedule_id)

    def occurrences_between(self, start: date, end: date) -> list[tuple[date, Schedule]]:
        """一次遍历返回区间内所有日程发生项，供回顾/统计使用。"""
        result: list[tuple[date, Schedule]] = []
        if end < start:
            return result
        day = start
        while day <= end:
            result.extend((day, schedule) for schedule in self.on(day))
            day += timedelta(days=1)
        return result

    def schedules_between(self, start: date, end: date) -> dict[str, list[Schedule]]:
        """按天返回区间内日程，周视图一次取齐，避免 7 次重复排序。"""
        result: dict[str, list[Schedule]] = {}
        if end < start:
            return result
        day = start
        while day <= end:
            key = day.isoformat()
            result[key] = []
            for schedule in self.all():
                if schedule.occurs_on(day):
                    if schedule.repeat == "none":
                        result[key].append(schedule)
                    else:
                        occurrence = self._occurrence(schedule, day)
                        if occurrence is not None:
                            result[key].append(occurrence)
                for source_day_text, override in schedule.exceptions.items():
                    if override.get("cancelled"):
                        continue
                    event_day = date.fromisoformat(override.get("date", source_day_text))
                    if event_day == day:
                        occurrence = self._occurrence(
                            schedule, date.fromisoformat(source_day_text), override
                        )
                        if occurrence is not None:
                            result[key].append(occurrence)
            day += timedelta(days=1)
        return result

    def on(self, day: date) -> list[Schedule]:
        return self.schedules_between(day, day).get(day.isoformat(), [])

    def markers_between(self, start: date, end: date) -> dict[str, str]:
        """返回 {iso_date: color}，color 为空字符串表示使用默认色。"""
        markers: dict[str, str] = {}
        for key, schedules in self.schedules_between(start, end).items():
            if schedules:
                markers[key] = next((item.color for item in schedules if item.color), "")
        return markers

    def conflicts(
        self,
        day: date,
        start_time: str,
        duration_minutes: int,
        *,
        exclude_id: str | None = None,
    ) -> list[Schedule]:
        """返回与给定时间段重叠的日程；全天日程与任意时间段冲突。"""
        start = datetime.strptime(f"{day.isoformat()} {start_time}", DATETIME_FORMAT)
        end = start + timedelta(minutes=duration_minutes)
        conflicts = []
        for event_day in (day - timedelta(days=1), day, day + timedelta(days=1)):
            for item in self.on(event_day):
                if item.id == exclude_id:
                    continue
                if not item.time:
                    if event_day == day:
                        conflicts.append(item)
                    continue
                item_start = item.start
                if item_start is not None:
                    item_end = item_start + timedelta(minutes=item.duration_minutes)
                    if start < item_end and item_start < end:
                        conflicts.append(item)
        return conflicts

    def free_time_slots(
        self, day: date, *, minimum_minutes: int = 30, start_hour: int = 6, end_hour: int = 24
    ) -> list[tuple[str, str]]:
        """列出工作时间轴内满足最小时长的空闲时段。"""
        start_bound = start_hour * 60
        end_bound = end_hour * 60
        day_start = datetime.combine(day, datetime.min.time())
        day_end = day_start + timedelta(days=1)
        occupied = []
        for event_day in (day - timedelta(days=1), day):
            for item in self.on(event_day):
                if not item.time:
                    if event_day == day:
                        return []
                    continue
                event_start = item.start
                if event_start is None:
                    continue
                event_end = event_start + timedelta(minutes=item.duration_minutes)
                clipped_start = max(day_start, event_start)
                clipped_end = min(day_end, event_end)
                if clipped_start < clipped_end:
                    start = int((clipped_start - day_start).total_seconds() // 60)
                    end = int((clipped_end - day_start).total_seconds() // 60)
                    occupied.append((start, min(end_bound, end)))
        occupied.sort()
        merged = []
        for start, end in occupied:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        slots = []
        cursor = start_bound
        for start, end in merged:
            if start - cursor >= minimum_minutes:
                slots.append((self._time_text(cursor), self._time_text(start)))
            cursor = max(cursor, end)
        if end_bound - cursor >= minimum_minutes:
            slots.append((self._time_text(cursor), self._time_text(end_bound)))
        return slots

    @staticmethod
    def _minutes(value: str) -> int:
        hour, minute = (int(part) for part in value.split(":", 1))
        return hour * 60 + minute

    @staticmethod
    def _time_text(value: int) -> str:
        return f"{value // 60:02d}:{value % 60:02d}"
