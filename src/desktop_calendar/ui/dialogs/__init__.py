# coding: utf-8
from .attendance import AttendanceDialog
from .attendance_rule import AttendanceRuleDialog
from .base import make_button_box, retranslate_button_box
from .city_picker import CityPickerDialog
from .game_2048 import Game2048Dialog
from .global_search import GlobalSearchDialog, SearchEntry
from .ics_import import ICSImportDialog
from .important_days import (
    AddImportantDayDialog,
    ImportantDayRemindDialog,
    ImportantDaysDialog,
)
from .messages import (
    msg_error,
    msg_info,
    msg_question,
    msg_warn,
    set_bundle_provider,
)
from .mini_games import (
    BinaryChallengeDialog,
    BugHuntDialog,
    CodeOutputQuizDialog,
    GameCenterDialog,
    MemoryGameDialog,
    ReactionGameDialog,
)
from .mood import MoodDialog
from .natural_schedule import NaturalScheduleDialog
from .picker import MonthYearPickerDialog
from .pomodoro import PomodoroDialog
from .reminder_center import ReminderCenterDialog
from .schedule import ScheduleDialog
from .schedule_remind import ScheduleRemindDialog
from .settings import SettingDialog
from .tasks import TasksDialog

__all__ = [
    # 通用消息弹窗
    "msg_info",
    "msg_warn",
    "msg_error",
    "msg_question",
    "set_bundle_provider",
    # 基础设施
    "make_button_box",
    "retranslate_button_box",
    # 具体对话框
    "AddImportantDayDialog",
    "ImportantDaysDialog",
    "ImportantDayRemindDialog",
    "SettingDialog",
    "MonthYearPickerDialog",
    "AttendanceDialog",
    "AttendanceRuleDialog",
    "PomodoroDialog",
    "Game2048Dialog",
    "GameCenterDialog",
    "MemoryGameDialog",
    "ReactionGameDialog",
    "BinaryChallengeDialog",
    "CodeOutputQuizDialog",
    "BugHuntDialog",
    "ScheduleDialog",
    "MoodDialog",
    "CityPickerDialog",
    "ScheduleRemindDialog",
    "GlobalSearchDialog",
    "SearchEntry",
    "TasksDialog",
    "NaturalScheduleDialog",
    "ReminderCenterDialog",
    "ICSImportDialog",
]
