# coding: utf-8
"""Theme-aware, keyboard-playable 2048 dialog."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from desktop_calendar.core.game_2048 import SIZE, Game2048
from desktop_calendar.ui.theme import ThemeBundle

from .base import fit_dialog_to_screen

_TILE_COLORS = {
    2: ("#EEE4DA", "#776E65"),
    4: ("#EDE0C8", "#776E65"),
    8: ("#F2B179", "#FFFFFF"),
    16: ("#F59563", "#FFFFFF"),
    32: ("#F67C5F", "#FFFFFF"),
    64: ("#F65E3B", "#FFFFFF"),
    128: ("#EDCF72", "#FFFFFF"),
    256: ("#EDCC61", "#FFFFFF"),
    512: ("#EDC850", "#FFFFFF"),
    1024: ("#EDC53F", "#FFFFFF"),
    2048: ("#EDC22E", "#FFFFFF"),
}
_DIRECTIONS = (
    ("←", "left"),
    ("↑", "up"),
    ("↓", "down"),
    ("→", "right"),
)


class Game2048Dialog(QDialog):
    def __init__(self, parent=None, bundle: ThemeBundle | None = None) -> None:
        super().__init__(parent)
        self._game = Game2048()
        self._scale = bundle.scale_factor if bundle is not None else 1.0
        self._resolver = bundle.resolver if bundle is not None else None
        self.setWindowTitle("休闲小游戏 · 2048")
        if bundle is not None:
            self.setStyleSheet(bundle.dialog.qss_standard)

        self._score = QLabel()
        self._score.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._score.setObjectName("game2048_score")
        self._status = QLabel("方向键或 WASD 移动方块，合成 2048 获胜")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(round(10 * self._scale))
        layout.addWidget(self._score)
        layout.addWidget(self._status)

        board_color = self._color("border_color", "#BBADA0")
        self._board = QWidget()
        self._board.setStyleSheet(
            f"background-color: {board_color}; border-radius: {round(8 * self._scale)}px;"
        )
        board_layout = QGridLayout(self._board)
        gap = max(4, round(7 * self._scale))
        board_layout.setContentsMargins(gap, gap, gap, gap)
        board_layout.setSpacing(gap)
        self._cells: list[list[QLabel]] = []
        cell_size = round(76 * self._scale)
        for row in range(SIZE):
            cell_row = []
            for column in range(SIZE):
                cell = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
                cell.setFixedSize(cell_size, cell_size)
                cell.setObjectName("game2048_tile")
                cell_row.append(cell)
                board_layout.addWidget(cell, row, column)
            self._cells.append(cell_row)
        layout.addWidget(self._board, alignment=Qt.AlignmentFlag.AlignHCenter)

        controls = QHBoxLayout()
        direction_names = {"left": "向左", "up": "向上", "down": "向下", "right": "向右"}
        for text, direction in _DIRECTIONS:
            button = QPushButton(text)
            button.setAccessibleName(direction_names[direction])
            button.clicked.connect(lambda _checked=False, move=direction: self._move(move))
            controls.addWidget(button)
        layout.addLayout(controls)

        self._restart = QPushButton("重新开始")
        self._restart.clicked.connect(self._restart_game)
        layout.addWidget(self._restart)

        for key, direction in (
            ("Left", "left"),
            ("A", "left"),
            ("Up", "up"),
            ("W", "up"),
            ("Down", "down"),
            ("S", "down"),
            ("Right", "right"),
            ("D", "right"),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda move=direction: self._move(move))

        fit_dialog_to_screen(
            self,
            (round(390 * self._scale), round(470 * self._scale)),
            minimum_size=(round(330 * self._scale), round(390 * self._scale)),
        )
        self._refresh_board()

    def _color(self, key: str, fallback: str) -> str:
        return self._resolver.color(key) if self._resolver is not None else fallback

    def _move(self, direction: str) -> None:
        changed = self._game.move(direction)
        if changed:
            self._refresh_board()

    def _restart_game(self) -> None:
        self._game.reset()
        self._status.setText("方向键或 WASD 移动方块，合成 2048 获胜")
        self._refresh_board()

    def _refresh_board(self) -> None:
        self._score.setText(f"得分：{self._game.score}")
        empty_color = self._color("bg_main", "#CDC1B4")
        for row, values in enumerate(self._game.grid):
            for column, value in enumerate(values):
                cell = self._cells[row][column]
                if value:
                    background, foreground = _TILE_COLORS.get(value, ("#3C3A32", "#FFFFFF"))
                    cell.setText(str(value))
                else:
                    background, foreground = empty_color, self._color("dialog_text", "#333333")
                    cell.clear()
                font_size = round((20 if value >= 1024 else 23) * self._scale)
                cell.setStyleSheet(
                    f"background-color: {background}; color: {foreground}; "
                    f"border-radius: {round(5 * self._scale)}px; "
                    f"font-size: {font_size}px; font-weight: 700;"
                )
        if self._game.won:
            self._status.setText("恭喜合成 2048！可以继续挑战更高分。")
        elif self._game.is_game_over():
            self._status.setText("棋盘已满，游戏结束。点击「重新开始」再来一局。")
