"""Daily entertainment fortunes for general, Western zodiac, and Chinese zodiac views."""

from __future__ import annotations

from datetime import date

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
)

from desktop_calendar.utils.datetime_format import format_date

from .sidebar_section import SidebarSection

_WESTERN_SIGNS = (
    "白羊座",
    "金牛座",
    "双子座",
    "巨蟹座",
    "狮子座",
    "处女座",
    "天秤座",
    "天蝎座",
    "射手座",
    "摩羯座",
    "水瓶座",
    "双鱼座",
)
_CHINESE_ZODIACS = (
    "鼠",
    "牛",
    "虎",
    "兔",
    "龙",
    "蛇",
    "马",
    "羊",
    "猴",
    "鸡",
    "狗",
    "猪",
)
_GENERAL_FORTUNES = (
    "适合按计划稳步推进，留出一点时间处理临时事项。",
    "沟通会带来新的思路，表达时不妨多一点耐心。",
    "先完成手头要事，再安排新的目标，节奏会更从容。",
    "适合整理与复盘；小小的进展也值得肯定。",
    "保持灵活，遇到变化时先观察再行动。",
    "给自己留些休息空间，状态稳定比赶进度更重要。",
    "今天适合把复杂任务拆成小步骤，逐项推进会更顺畅。",
    "主动记录灵感与待办，清晰的选择能减少犹豫。",
    "与熟悉的人多沟通一步，容易发现之前忽略的机会。",
    "先处理最重要的一件事，其他事务会自然变得更有条理。",
    "适合低调踏实地推进，持续的小进展值得保持。",
    "给计划留一点缓冲，弹性安排会让今天更轻松。",
)
_WESTERN_FORTUNES = (
    "主动迈出第一步，清晰表达会让合作更顺利。",
    "放慢节奏做好取舍，稳定推进比临时加速更有效。",
    "新想法值得记录，先整理重点再付诸行动。",
    "关注身边人的需求，耐心交流有助于化解误会。",
    "给计划留些弹性，临场调整会带来更好的结果。",
    "适合专注收尾，完成一件小事也能积累信心。",
    "把握好分寸，坦诚沟通能让关系更加轻松。",
    "先照顾好自己的状态，再处理复杂任务。",
    "适合复盘近期进展，从经验中找到下一步方向。",
    "保持务实，面对选择时优先考虑长期价值。",
    "与人协作时明确分工，效率和默契都会提升。",
    "不必追求事事完美，按部就班也能获得进展。",
)
_CHINESE_FORTUNES = (
    "适合稳步推进安排，提前核对细节会更安心。",
    "整理手头事务、补齐遗漏，能为后续减少阻碍。",
    "主动沟通有助于增进理解，合作时注意彼此节奏。",
    "把精力放在可掌握的事情上，循序渐进即可。",
    "适合尝试小调整，从容易完成的一步开始。",
    "留意劳逸平衡，给日常安排一些弹性。",
    "今天适合沉下心处理积累已久的小事。",
    "遇到变化先观察再回应，稳妥处理更有余地。",
    "明确目标与优先级，避免因分心而增加负担。",
    "保持友善与耐心，交流中的细节值得留意。",
    "适合复查计划，必要时及时调整预期。",
    "照顾好休息与饮水，充足精力能带来好状态。",
)


def _daily_pick(options: tuple[str, ...], day: date, offset: int = 0) -> str:
    return options[(day.toordinal() + offset) % len(options)]


class DailyFortuneWidget(SidebarSection):
    def __init__(self, cfg, parent=None):
        super().__init__(
            "每日运势",
            object_name="daily_fortune",
            header_name="daily_fortune_header",
            toggle_name="daily_fortune_toggle",
            body_name="daily_fortune_body",
            expanded=True,
            parent=parent,
        )
        self._cfg = cfg
        self._date_label = QLabel(self._body)
        self._date_label.setObjectName("daily_fortune_date")
        self._date_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._date_label.setWordWrap(True)

        self._general_label = self._fortune_label("daily_fortune_general")
        western_row, self._western_selector, self._western_label = self._selector(
            "星座运势", "daily_fortune_western", _WESTERN_SIGNS, "western_sign"
        )
        chinese_row, self._chinese_selector, self._chinese_label = self._selector(
            "生肖运势", "daily_fortune_chinese", _CHINESE_ZODIACS, "chinese_zodiac"
        )
        self._disclaimer = QLabel("运势内容仅供娱乐参考", self._body)
        self._disclaimer.setObjectName("daily_fortune_disclaimer")
        self._disclaimer.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._disclaimer.setWordWrap(True)

        self._body_layout.setContentsMargins(8, 6, 8, 10)
        self._body_layout.setSpacing(5)
        self._body_layout.addWidget(self._date_label)
        self._body_layout.addWidget(self._general_label)
        self._body_layout.addLayout(western_row)
        self._body_layout.addWidget(self._western_label)
        self._body_layout.addLayout(chinese_row)
        self._body_layout.addWidget(self._chinese_label)
        self._body_layout.addWidget(self._disclaimer)
        self._update_fortunes()

        self._day_timer = QTimer(self)
        self._day_timer.setInterval(15 * 60 * 1000)
        self._day_timer.timeout.connect(self._update_fortunes)
        self._day_timer.start()
        self._stopped = False

    def apply_theme(self, bundle) -> None:
        self.setStyleSheet(bundle.qss.sidebar_services)

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._day_timer.stop()

    def _fortune_label(self, object_name: str) -> QLabel:
        label = QLabel(self._body)
        label.setObjectName(object_name)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    def _selector(
        self,
        title: str,
        object_name: str,
        options: tuple[str, ...],
        config_key: str,
    ) -> tuple[QHBoxLayout, QComboBox, QLabel]:
        row = QHBoxLayout()
        row_label = QLabel(title, self._body)
        row_label.setObjectName(f"{object_name}_title")
        row_label.setWordWrap(True)
        row_label.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        selector = QComboBox(self._body)
        selector.setObjectName(f"{object_name}_selector")
        selector.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        selector.setMinimumContentsLength(2)
        selector.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        selector.addItem(f"选择{title[:-2]}", "")
        for option in options:
            selector.addItem(option, option)
        selected = self._cfg.get(config_key, "")
        index = selector.findData(selected)
        selector.setCurrentIndex(index if index >= 0 else 0)
        row.addWidget(row_label)
        row.addWidget(selector, stretch=1)

        content = self._fortune_label(object_name)
        selector.currentIndexChanged.connect(
            lambda _index, key=config_key, control=selector: self._selection_changed(key, control)
        )
        return row, selector, content

    def _selection_changed(self, key: str, selector: QComboBox) -> None:
        value = selector.currentData()
        if isinstance(self._cfg, dict):
            self._cfg[key] = value
        else:
            self._cfg.set(key, value)
        self._update_fortunes()

    def _update_fortunes(self) -> None:
        today = date.today()
        self._date_label.setText(format_date(today))
        self._general_label.setText(f"综合运势：{_daily_pick(_GENERAL_FORTUNES, today)}")

        western_sign = self._western_selector.currentData()
        if western_sign:
            offset = _WESTERN_SIGNS.index(western_sign)
            content = _daily_pick(_WESTERN_FORTUNES, today, offset)
            self._western_label.setText(f"{western_sign}：{content}")
        else:
            self._western_label.setText("选择星座后查看对应运势。")

        chinese_zodiac = self._chinese_selector.currentData()
        if chinese_zodiac:
            offset = _CHINESE_ZODIACS.index(chinese_zodiac)
            content = _daily_pick(_CHINESE_FORTUNES, today, offset)
            self._chinese_label.setText(f"{chinese_zodiac}：{content}")
        else:
            self._chinese_label.setText("选择生肖后查看对应运势。")
