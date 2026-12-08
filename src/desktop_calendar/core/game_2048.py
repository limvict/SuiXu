# coding: utf-8
"""2048 game rules, kept independent from the UI."""

from __future__ import annotations

import random

SIZE = 4
TARGET = 2048
_DIRECTIONS = {"up", "down", "left", "right"}


class Game2048:
    def __init__(self, *, seed: int | None = None) -> None:
        self._random = random.Random(seed)
        self.grid: list[list[int]] = []
        self.score = 0
        self.won = False
        self.reset()

    def reset(self) -> None:
        self.grid = [[0] * SIZE for _ in range(SIZE)]
        self.score = 0
        self.won = False
        self._spawn_tile()
        self._spawn_tile()

    def move(self, direction: str) -> bool:
        if direction not in _DIRECTIONS:
            raise ValueError(f"Unknown direction: {direction!r}")

        updated = [row.copy() for row in self.grid]
        gained = 0
        if direction in ("left", "right"):
            for row_index, row in enumerate(self.grid):
                line = row if direction == "left" else row[::-1]
                moved, points = self._merge_line(line)
                updated[row_index] = moved if direction == "left" else moved[::-1]
                gained += points
        else:
            for column in range(SIZE):
                line = [self.grid[row][column] for row in range(SIZE)]
                if direction == "down":
                    line.reverse()
                moved, points = self._merge_line(line)
                if direction == "down":
                    moved.reverse()
                for row, value in enumerate(moved):
                    updated[row][column] = value
                gained += points

        if updated == self.grid:
            return False

        self.grid = updated
        self.score += gained
        if not self.won and any(value >= TARGET for row in self.grid for value in row):
            self.won = True
        self._spawn_tile()
        return True

    @staticmethod
    def _merge_line(line: list[int]) -> tuple[list[int], int]:
        compact = [value for value in line if value]
        merged: list[int] = []
        score = 0
        index = 0
        while index < len(compact):
            value = compact[index]
            if index + 1 < len(compact) and value == compact[index + 1]:
                value *= 2
                score += value
                index += 1
            merged.append(value)
            index += 1
        return merged + [0] * (SIZE - len(merged)), score

    def is_game_over(self) -> bool:
        if any(0 in row for row in self.grid):
            return False
        return not any(
            self.grid[row][column] == self.grid[row + row_delta][column + column_delta]
            for row in range(SIZE)
            for column in range(SIZE)
            for row_delta, column_delta in ((1, 0), (0, 1))
            if row + row_delta < SIZE and column + column_delta < SIZE
        )

    def _spawn_tile(self) -> None:
        empty = [
            (row, column)
            for row in range(SIZE)
            for column in range(SIZE)
            if self.grid[row][column] == 0
        ]
        if not empty:
            return
        row, column = self._random.choice(empty)
        self.grid[row][column] = 4 if self._random.random() < 0.1 else 2
