# coding: utf-8
"""Casual mini-games available from the game-center window."""

from __future__ import annotations

import random
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from desktop_calendar.ui.theme import ThemeBundle

from .base import fit_dialog_to_screen
from .game_2048 import Game2048Dialog


class MemoryGameDialog(QDialog):
    _SYMBOLS = ("★", "◆", "●", "▲", "♥", "☀", "☂", "♫")

    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._resolver = bundle.resolver if bundle is not None else None
        self._cards: list[str] = []
        self._buttons: list[QPushButton] = []
        self._revealed: list[int] = []
        self._matched: set[int] = set()
        self._moves = 0
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._hide_unmatched)

        self.setWindowTitle("休闲小游戏 · 记忆配对")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)
        layout = QVBoxLayout(self)
        self._status = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status)
        board = QGridLayout()
        board.setSpacing(round(8 * self._scale))
        for index in range(16):
            button = QPushButton("？")
            button.setFixedSize(round(70 * self._scale), round(62 * self._scale))
            button.clicked.connect(lambda _checked=False, card=index: self._flip(card))
            self._buttons.append(button)
            board.addWidget(button, index // 4, index % 4)
        layout.addLayout(board)
        row = QHBoxLayout()
        restart = QPushButton("重新开始")
        restart.clicked.connect(self._reset)
        row.addWidget(restart)
        layout.addLayout(row)
        fit_dialog_to_screen(
            self,
            (round(370 * self._scale), round(390 * self._scale)),
            minimum_size=(round(320 * self._scale), round(340 * self._scale)),
        )
        self._reset()

    def _reset(self) -> None:
        self._hide_timer.stop()
        self._cards = list(self._SYMBOLS) * 2
        random.shuffle(self._cards)
        self._revealed.clear()
        self._matched.clear()
        self._moves = 0
        for button in self._buttons:
            button.setText("？")
            button.setEnabled(True)
            button.setStyleSheet("")
        self._update_status()

    def _flip(self, index: int) -> None:
        if index in self._matched or index in self._revealed or len(self._revealed) == 2:
            return
        self._revealed.append(index)
        self._buttons[index].setText(self._cards[index])
        if len(self._revealed) == 2:
            self._moves += 1
            first, second = self._revealed
            if self._cards[first] == self._cards[second]:
                self._matched.update((first, second))
                for card in (first, second):
                    self._buttons[card].setEnabled(False)
                    self._buttons[card].setStyleSheet(
                        f"color: {self._color('today_bg', '#7C947E')}; font-weight: 700;"
                    )
                self._revealed.clear()
            else:
                self._hide_timer.start(750)
        self._update_status()

    def _hide_unmatched(self) -> None:
        for index in self._revealed:
            self._buttons[index].setText("？")
        self._revealed.clear()

    def _update_status(self) -> None:
        if len(self._matched) == len(self._cards):
            self._status.setText(f"全部配对成功！共用了 {self._moves} 次。")
        else:
            self._status.setText(
                f"翻牌配对：已配对 {len(self._matched) // 2}/8 · 翻牌 {self._moves} 次"
            )

    def _color(self, key: str, fallback: str) -> str:
        return self._resolver.color(key) if self._resolver is not None else fallback


class ReactionGameDialog(QDialog):
    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._resolver = bundle.resolver if bundle is not None else None
        self._state = "idle"
        self._started_at = 0.0
        self._best_ms: int | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._reaction_ready)

        self.setWindowTitle("休闲小游戏 · 反应挑战")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)
        layout = QVBoxLayout(self)
        layout.setSpacing(round(12 * self._scale))
        self._status = QLabel("点击开始，等颜色变绿后尽快点击！")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._tap = QPushButton("开始挑战")
        self._tap.setMinimumHeight(round(100 * self._scale))
        self._tap.clicked.connect(self._handle_tap)
        layout.addWidget(self._tap)
        self._best = QLabel("个人最佳：—")
        self._best.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._best)
        fit_dialog_to_screen(
            self,
            (round(340 * self._scale), round(270 * self._scale)),
            minimum_size=(round(300 * self._scale), round(230 * self._scale)),
        )

    def _handle_tap(self) -> None:
        if self._state == "idle":
            self._state = "waiting"
            self._tap.setText("等变绿…")
            self._tap.setStyleSheet("background-color: #D98952; color: white;")
            self._status.setText("准备好了吗？别太早点击！")
            self._timer.start(random.randint(1200, 3500))
        elif self._state == "waiting":
            self._timer.stop()
            self._state = "idle"
            self._tap.setText("再试一次")
            self._tap.setStyleSheet("")
            self._status.setText("太快啦！点击再试一次。")
        elif self._state == "ready":
            elapsed = max(0, round((time.perf_counter() - self._started_at) * 1000))
            self._state = "idle"
            self._tap.setText("再挑战一次")
            self._tap.setStyleSheet("")
            self._status.setText(f"你的反应时间：{elapsed} 毫秒")
            if self._best_ms is None or elapsed < self._best_ms:
                self._best_ms = elapsed
                self._best.setText(f"个人最佳：{elapsed} 毫秒")

    def _reaction_ready(self) -> None:
        if self._state != "waiting":
            return
        self._state = "ready"
        self._started_at = time.perf_counter()
        self._tap.setText("现在点击！")
        self._tap.setStyleSheet("background-color: #58A66A; color: white;")
        self._status.setText("绿灯亮了，点击按钮！")


class BinaryChallengeDialog(QDialog):
    """Convert decimal numbers to binary in a sequence of quick rounds."""

    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._round = 0
        self._score = 0
        self._total_rounds = 5
        self._answer = 0
        self.setWindowTitle("开发者小游戏 · 二进制速算")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)

        layout = QVBoxLayout(self)
        layout.setSpacing(round(12 * self._scale))
        self._progress = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._question = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._question.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(self._progress)
        layout.addWidget(self._question)
        self._input = QLineEdit()
        self._input.setPlaceholderText("输入二进制，例如 10101101")
        self._input.setMaxLength(8)
        self._input.returnPressed.connect(self._submit)
        layout.addWidget(self._input)
        self._status = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status)
        self._submit_button = QPushButton("提交答案")
        self._submit_button.clicked.connect(self._submit)
        layout.addWidget(self._submit_button)
        fit_dialog_to_screen(
            self,
            (round(370 * self._scale), round(280 * self._scale)),
            minimum_size=(round(320 * self._scale), round(240 * self._scale)),
        )
        self._next_question()

    def _next_question(self) -> None:
        if self._round >= self._total_rounds:
            self._question.setText(f"挑战完成！得分：{self._score}/{self._total_rounds}")
            self._input.hide()
            self._submit_button.setText("再来一轮")
            self._status.setText("点击重新开始")
            return
        self._answer = random.randint(16, 255)
        self._progress.setText(f"第 {self._round + 1}/{self._total_rounds} 题 · 得分 {self._score}")
        self._question.setText(f"将十进制 {self._answer} 转换为二进制")
        self._input.clear()
        self._input.show()
        self._input.setFocus()
        self._submit_button.setText("提交答案")

    def _submit(self) -> None:
        if self._round >= self._total_rounds:
            self._round = 0
            self._score = 0
            self._status.clear()
            self._next_question()
            return
        answer = self._input.text().strip()
        if not answer or any(bit not in "01" for bit in answer):
            self._status.setText("请输入仅包含 0 和 1 的二进制数。")
            return
        correct = answer.lstrip("0") or "0"
        expected = format(self._answer, "b")
        self._round += 1
        if correct == expected:
            self._score += 1
            self._status.setText("正确！")
        else:
            self._status.setText(f"再想想？正确答案是 {expected}")
        self._next_question()


class CodeOutputQuizDialog(QDialog):
    """Guess the output of a short Python expression."""

    _QUESTIONS = (
        ("print(3 * 'ha')", ("hahaha", "9", "ha ha ha"), 0),
        ("print(bool([]), bool('0'))", ("True True", "False True", "False False"), 1),
        ("print(10 // 3, 10 % 3)", ("3 1", "3.33 1", "3 0"), 0),
        ("print('py' + 'thon' == 'python')", ("False", "True", "报错"), 1),
        ("print(list(range(2, 8, 2)))", ("[2, 4, 6]", "[2, 4, 6, 8]", "[0, 2, 4, 6]"), 0),
    )

    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._questions = list(self._QUESTIONS)
        random.shuffle(self._questions)
        self._index = 0
        self._score = 0
        self.setWindowTitle("开发者小游戏 · 代码输出猜猜看")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)

        layout = QVBoxLayout(self)
        layout.setSpacing(round(12 * self._scale))
        self._progress = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._snippet = QLabel()
        self._snippet.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._snippet.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._snippet.setStyleSheet("font-family: Consolas, monospace; font-size: 18px;")
        self._status = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        layout.addWidget(self._progress)
        layout.addWidget(self._snippet)
        self._answers = []
        for answer_index in range(3):
            button = QPushButton()
            button.clicked.connect(
                lambda _checked=False, selected=answer_index: self._answer(selected)
            )
            self._answers.append(button)
            layout.addWidget(button)
        layout.addWidget(self._status)
        fit_dialog_to_screen(
            self,
            (round(390 * self._scale), round(340 * self._scale)),
            minimum_size=(round(330 * self._scale), round(290 * self._scale)),
        )
        self._show_question()

    def _show_question(self) -> None:
        if self._index >= len(self._questions):
            self._progress.setText(f"挑战完成 · 答对 {self._score}/{len(self._questions)} 题")
            self._snippet.setText("不错，继续保持代码手感！")
            self._status.setText("")
            for button in self._answers:
                button.hide()
            restart = QPushButton("再玩一次", self)
            restart.clicked.connect(self._restart)
            self.layout().addWidget(restart)
            self._restart_button = restart
            return
        snippet, options, _correct = self._questions[self._index]
        self._progress.setText(
            f"第 {self._index + 1}/{len(self._questions)} 题 · 得分 {self._score}"
        )
        self._snippet.setText(snippet)
        for button, option in zip(self._answers, options, strict=True):
            button.setText(option)
            button.show()

    def _answer(self, selected: int) -> None:
        if self._index >= len(self._questions):
            return
        _snippet, options, correct = self._questions[self._index]
        self._score += selected == correct
        self._status.setText("答对了！" if selected == correct else f"正确输出：{options[correct]}")
        self._index += 1
        self._show_question()

    def _restart(self) -> None:
        self._index = 0
        self._score = 0
        self._status.clear()
        random.shuffle(self._questions)
        if hasattr(self, "_restart_button"):
            self._restart_button.deleteLater()
            del self._restart_button
        self._show_question()


class BugHuntDialog(QDialog):
    """Pick the line containing a small, intentional Python bug."""

    _CASES = (
        (
            (
                "1  total = 0",
                "2  for value in [2, 4, 6]:",
                "3      total = value",
                "4  print(total)",
            ),
            3,
            "累加应使用 total += value",
        ),
        (
            ("1  name = 'Ada'", "2  if name = 'Ada':", "3      print('hello')", "4  else:"),
            1,
            "条件比较应使用 ==，单个 = 是赋值",
        ),
        (
            (
                "1  items = [1, 2, 3]",
                "2  for index in range(len(items)):",
                "3      print(items[index + 1])",
                "4  print('done')",
            ),
            3,
            "最后一次循环访问了越界的 index + 1",
        ),
        (
            (
                "1  message = 'hello'",
                "2  print(message.upper)",
                "3  print('done')",
                "4  print('bye')",
            ),
            2,
            "要调用方法，应写 message.upper()",
        ),
        (
            (
                "1  count = 3",
                "2  while count > 0:",
                "3      print(count)",
                "4      count = count + 1",
            ),
            4,
            "循环变量应递减，否则条件永远为真",
        ),
    )

    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._resolver = bundle.resolver if bundle is not None else None
        self._cases = list(self._CASES)
        random.shuffle(self._cases)
        self._index = 0
        self._score = 0
        self.setWindowTitle("开发者小游戏 · 找出 Bug")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)

        layout = QVBoxLayout(self)
        layout.setSpacing(round(10 * self._scale))
        self._progress = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._prompt = QLabel("下面这段代码中哪一行有问题？")
        self._prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._progress)
        layout.addWidget(self._prompt)
        self._snippet = QLabel()
        self._snippet.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._snippet.setStyleSheet("font-family: Consolas, monospace;")
        layout.addWidget(self._snippet)
        self._line_choices = []
        choices = QHBoxLayout()
        for line_number in range(1, 5):
            choice = QRadioButton(f"第 {line_number} 行")
            self._line_choices.append(choice)
            choices.addWidget(choice)
        layout.addLayout(choices)
        self._status = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._check_button = QPushButton("检查")
        self._check_button.clicked.connect(self._check)
        layout.addWidget(self._check_button)
        fit_dialog_to_screen(
            self,
            (round(430 * self._scale), round(340 * self._scale)),
            minimum_size=(round(350 * self._scale), round(290 * self._scale)),
        )
        self._show_case()

    def _show_case(self) -> None:
        if self._index >= len(self._cases):
            self._progress.setText(f"找 Bug 完成 · 找对 {self._score}/{len(self._cases)} 题")
            self._prompt.setText("眼力不错，继续保持！")
            self._snippet.clear()
            self._status.clear()
            for choice in self._line_choices:
                choice.hide()
            self._check_button.setText("再玩一次")
            return
        lines, _bug_line, _explanation = self._cases[self._index]
        self._progress.setText(f"第 {self._index + 1}/{len(self._cases)} 题 · 得分 {self._score}")
        self._snippet.setText("\n".join(lines))
        self._snippet.setStyleSheet(
            f"font-family: Consolas, monospace; color: {self._color('dialog_text', '#333333')};"
        )
        for choice in self._line_choices:
            choice.setAutoExclusive(False)
            choice.setChecked(False)
            choice.setAutoExclusive(True)
            choice.show()
        self._prompt.setText("下面这段代码中哪一行有问题？")
        self._check_button.setText("检查")

    def _check(self) -> None:
        if self._index >= len(self._cases):
            self._restart()
            return
        selected = next(
            (index + 1 for index, choice in enumerate(self._line_choices) if choice.isChecked()),
            None,
        )
        if selected is None:
            self._status.setText("先选择一行再检查。")
            return
        _lines, bug_line, explanation = self._cases[self._index]
        if selected == bug_line:
            self._score += 1
            self._status.setText(f"找到了！{explanation}")
        else:
            self._status.setText(f"正确答案是第 {bug_line} 行：{explanation}")
        self._index += 1
        self._show_case()

    def _restart(self) -> None:
        self._index = 0
        self._score = 0
        self._status.clear()
        random.shuffle(self._cases)
        self._show_case()

    def _color(self, key: str, fallback: str) -> str:
        resolver = getattr(self, "_resolver", None)
        return resolver.color(key) if resolver is not None else fallback


class GameCenterDialog(QDialog):
    """A standalone launcher that keeps one window open for each selected game."""

    _GAMES = (
        ("2048", "数字合成", "滑动方块，合并数字，挑战 2048。"),
        ("memory", "记忆配对", "翻开卡片，找出 8 组相同图案。"),
        ("reaction", "反应挑战", "等待绿灯亮起，测试你的反应速度。"),
        ("binary", "二进制速算", "把十进制转换成二进制，连续答题挑战手速。"),
        ("code_output", "代码输出猜猜看", "猜一猜几段 Python 代码会打印什么。"),
        ("bug_hunt", "找出 Bug", "从代码片段中找出有问题的那一行。"),
    )
    _SECTIONS = (
        ("轻松一刻", "随时开始一局，换换心情", ("2048", "memory", "reaction", "binary")),
        ("代码挑战", "用一点逻辑，解锁程序员乐趣", ("code_output", "bug_hunt")),
    )

    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._bundle = bundle
        self._open_games: dict[str, QDialog] = {}
        self._scale = bundle.scale_factor if bundle else 1.0
        self._resolver = bundle.resolver if bundle else None
        self.setWindowTitle("岁序 · 休闲小游戏")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(round(value * self._scale) for value in (20, 18, 20, 16)))
        layout.setSpacing(round(12 * self._scale))
        header = QVBoxLayout()
        header.setSpacing(round(4 * self._scale))
        title = QLabel("小游戏")
        title.setObjectName("mini_games_title")
        title.setStyleSheet(f"font-size: {round(22 * self._scale)}px; font-weight: 700;")
        subtitle = QLabel("选一款喜欢的游戏，给自己几分钟轻松时光")
        subtitle.setObjectName("mini_games_subtitle")
        subtitle.setWordWrap(True)
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        game_list = QVBoxLayout(content)
        game_list.setContentsMargins(2, 4, 2, 4)
        game_list.setSpacing(round(18 * self._scale))
        self._game_buttons: dict[str, QPushButton] = {}
        game_details = {game_id: (name, description) for game_id, name, description in self._GAMES}
        for section_title, section_description, game_ids in self._SECTIONS:
            section = QVBoxLayout()
            section.setContentsMargins(0, 0, 0, 0)
            section.setSpacing(round(8 * self._scale))
            heading = QHBoxLayout()
            heading.setSpacing(round(8 * self._scale))
            heading_title = QLabel(section_title)
            heading_title.setStyleSheet(
                f"font-size: {round(15 * self._scale)}px; font-weight: 700;"
            )
            heading_description = QLabel(section_description)
            heading_description.setWordWrap(True)
            heading.addWidget(heading_title)
            heading.addWidget(heading_description, 1)
            section.addLayout(heading)

            cards = QGridLayout()
            cards.setContentsMargins(0, 0, 0, 0)
            cards.setHorizontalSpacing(round(10 * self._scale))
            cards.setVerticalSpacing(round(10 * self._scale))
            for index, game_id in enumerate(game_ids):
                name, description = game_details[game_id]
                card = QWidget()
                card.setObjectName("mini_game_card")
                card.setStyleSheet(
                    "QWidget#mini_game_card {"
                    f"background-color: {self._color('input_bg', '#F6F5F2')};"
                    f"border: 1px solid {self._color('border_color', '#D8D5CF')};"
                    f"border-radius: {round(10 * self._scale)}px;"
                    "}"
                )
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(
                    *(round(value * self._scale) for value in (12, 10, 12, 10))
                )
                card_layout.setSpacing(round(5 * self._scale))

                game_title = QLabel(name)
                game_title.setObjectName(f"mini_game_title_{game_id}")
                game_title.setStyleSheet(
                    f"font-size: {round(14 * self._scale)}px; font-weight: 700;"
                )
                game_description = QLabel(description)
                game_description.setWordWrap(True)
                game_description.setMinimumHeight(round(34 * self._scale))
                button = QPushButton("开始游戏")
                button.setObjectName(f"mini_game_{game_id}")
                button.setAccessibleName(f"开始{name}")
                button.setToolTip(f"打开{name}")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _checked=False, key=game_id: self.open_game(key))
                self._game_buttons[game_id] = button

                card_layout.addWidget(game_title)
                card_layout.addWidget(game_description, 1)
                card_layout.addWidget(button)
                cards.addWidget(card, index // 2, index % 2)
            section.addLayout(cards)
            game_list.addLayout(section)
        game_list.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)
        fit_dialog_to_screen(
            self,
            (round(500 * self._scale), round(620 * self._scale)),
            minimum_size=(round(360 * self._scale), round(430 * self._scale)),
        )

    def _color(self, key: str, fallback: str) -> str:
        return self._resolver.color(key) if self._resolver is not None else fallback

    def open_game(self, game_id: str) -> QDialog:
        if game_id not in {key for key, _, _ in self._GAMES}:
            raise ValueError(f"Unknown mini-game: {game_id!r}")
        existing = self._open_games.get(game_id)
        if existing is not None:
            existing.show()
            existing.raise_()
            existing.activateWindow()
            return existing

        game_type = {
            "2048": Game2048Dialog,
            "memory": MemoryGameDialog,
            "reaction": ReactionGameDialog,
            "binary": BinaryChallengeDialog,
            "code_output": CodeOutputQuizDialog,
            "bug_hunt": BugHuntDialog,
        }[game_id]
        dialog = game_type(self, bundle=self._bundle)
        self._open_games[game_id] = dialog
        dialog.show()
        return dialog


__all__ = [
    "BinaryChallengeDialog",
    "BugHuntDialog",
    "CodeOutputQuizDialog",
    "GameCenterDialog",
    "MemoryGameDialog",
    "ReactionGameDialog",
]
