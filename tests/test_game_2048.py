import pytest

from desktop_calendar.config.constants import DEFAULT_THEME
from desktop_calendar.core.game_2048 import Game2048
from desktop_calendar.ui.dialogs.game_2048 import Game2048Dialog
from desktop_calendar.ui.dialogs.mini_games import (
    BinaryChallengeDialog,
    BugHuntDialog,
    CodeOutputQuizDialog,
    GameCenterDialog,
    MemoryGameDialog,
    ReactionGameDialog,
)
from desktop_calendar.ui.theme.bundle import build_bundle


def _game_with_grid(grid):
    game = Game2048(seed=1)
    game.grid = [row.copy() for row in grid]
    game.score = 0
    game.won = False
    return game


def test_left_move_merges_each_pair_once_and_updates_score():
    game = _game_with_grid(
        [
            [2, 2, 2, 2],
            [4, 4, 8, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
        ]
    )

    assert game.move("left")
    assert game.grid[0] == [4, 4, 0, 0]
    assert game.grid[1] == [8, 8, 0, 0]
    assert game.score == 16
    assert sum(value != 0 for row in game.grid for value in row) == 5


def test_vertical_and_reverse_moves_follow_direction():
    game = _game_with_grid(
        [
            [2, 0, 0, 0],
            [2, 0, 0, 0],
            [4, 0, 0, 0],
            [0, 0, 0, 0],
        ]
    )

    assert game.move("down")
    assert [row[0] for row in game.grid][2:] == [4, 4]
    assert game.score == 4

    game = _game_with_grid(
        [
            [2, 2, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
        ]
    )
    assert game.move("right")
    assert game.grid[0][3] == 4


def test_unchanged_move_does_not_spawn_or_change_score():
    game = _game_with_grid(
        [
            [2, 0, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
        ]
    )
    before = [row.copy() for row in game.grid]

    assert not game.move("left")
    assert game.grid == before
    assert game.score == 0


def test_win_state_and_game_over_detection():
    game = _game_with_grid(
        [
            [1024, 1024, 2, 4],
            [8, 16, 32, 64],
            [4, 8, 16, 32],
            [16, 32, 64, 128],
        ]
    )

    assert not game.is_game_over()
    assert game.move("left")
    assert game.won
    assert game.score == 2048

    game.grid = [
        [2, 4, 2, 4],
        [4, 2, 4, 2],
        [2, 4, 2, 4],
        [4, 2, 4, 2],
    ]
    assert game.is_game_over()


def test_reset_starts_with_two_tiles_and_invalid_direction_is_rejected():
    game = Game2048(seed=2)
    assert sum(value != 0 for row in game.grid for value in row) == 2
    with pytest.raises(ValueError, match="Unknown direction"):
        game.move("diagonal")

    game.score = 10
    game.reset()
    assert game.score == 0
    assert not game.won
    assert sum(value != 0 for row in game.grid for value in row) == 2


def test_dialog_moves_tiles_updates_score_and_restarts(qapp):
    dialog = Game2048Dialog()
    try:
        dialog._game.grid = [
            [2, 2, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
        ]
        dialog._game.score = 0
        dialog._move("left")

        assert dialog._game.score == 4
        assert dialog._cells[0][0].text() == "4"
        assert dialog._score.text() == "得分：4"

        dialog._restart_game()
        assert dialog._game.score == 0
        assert sum(cell.text() != "" for row in dialog._cells for cell in row) == 2
    finally:
        dialog.close()


def test_game_center_opens_each_game_in_its_own_reusable_window(qapp):
    center = GameCenterDialog(bundle=build_bundle("light", dict(DEFAULT_THEME)))
    try:
        assert set(center._game_buttons) == {
            "2048",
            "memory",
            "reaction",
            "binary",
            "code_output",
            "bug_hunt",
        }
        first = center.open_game("memory")
        assert isinstance(first, MemoryGameDialog)
        assert center.open_game("memory") is first
        assert isinstance(center.open_game("reaction"), ReactionGameDialog)
        assert isinstance(center.open_game("2048"), Game2048Dialog)
        assert isinstance(center.open_game("binary"), BinaryChallengeDialog)
        assert isinstance(center.open_game("code_output"), CodeOutputQuizDialog)
        assert isinstance(center.open_game("bug_hunt"), BugHuntDialog)
    finally:
        for game in center._open_games.values():
            game.close()
        center.close()


def test_memory_game_matches_pairs_and_restarts(qapp):
    dialog = MemoryGameDialog()
    try:
        dialog._cards = (
            ["A", "A"]
            + ["B"] * 2
            + ["C"] * 2
            + ["D"] * 2
            + [
                "E",
                "E",
                "F",
                "F",
                "G",
                "G",
                "H",
                "H",
            ]
        )
        dialog._flip(0)
        dialog._flip(1)
        assert dialog._matched == {0, 1}
        assert dialog._buttons[0].isEnabled() is False
        assert "已配对 1/8" in dialog._status.text()
        dialog._reset()
        assert not dialog._matched
        assert dialog._moves == 0
    finally:
        dialog.close()


def test_reaction_game_handles_early_tap_and_records_best_time(qapp, monkeypatch):
    dialog = ReactionGameDialog()
    try:
        dialog._handle_tap()
        assert dialog._state == "waiting"
        dialog._handle_tap()
        assert dialog._state == "idle"
        assert "太快" in dialog._status.text()

        dialog._state = "waiting"
        dialog._reaction_ready()
        monkeypatch.setattr(
            "desktop_calendar.ui.dialogs.mini_games.time.perf_counter", lambda: 5.25
        )
        dialog._started_at = 5.0
        dialog._handle_tap()
        assert dialog._best_ms == 250
        assert "250 毫秒" in dialog._status.text()
    finally:
        dialog.close()


def test_binary_challenge_validates_answers_and_finishes(qapp, monkeypatch):
    monkeypatch.setattr("desktop_calendar.ui.dialogs.mini_games.random.randint", lambda _a, _b: 10)
    dialog = BinaryChallengeDialog()
    try:
        dialog._answer = 10
        dialog._input.setText("10x")
        dialog._submit()
        assert "仅包含 0 和 1" in dialog._status.text()
        assert dialog._round == 0

        for answer in ("1010", "0", "0", "0", "0"):
            dialog._input.setText(answer)
            dialog._submit()
        assert dialog._score == 1
        assert dialog._round == 5
        assert dialog._question.text() == "挑战完成！得分：1/5"
        dialog._submit()
        assert dialog._round == 0
        assert dialog._score == 0
    finally:
        dialog.close()


def test_code_output_quiz_scores_answers_and_can_restart(qapp):
    dialog = CodeOutputQuizDialog()
    try:
        dialog._questions = [("print(3 * 'ha')", ("hahaha", "9", "ha ha ha"), 0)]
        dialog._index = 0
        dialog._score = 0
        dialog._show_question()
        dialog._answer(0)
        assert dialog._score == 1
        assert "答对 1/1" in dialog._progress.text()
        assert dialog._answers[0].isHidden()
        dialog._restart()
        assert dialog._index == 0
        assert not dialog._answers[0].isHidden()
    finally:
        dialog.close()


def test_bug_hunt_checks_selected_line_and_restarts(qapp):
    dialog = BugHuntDialog()
    try:
        dialog._cases = [
            (("1  x = 1", "2  x = x + 1", "3  print(x)", "4  print('done')"), 2, "问题在这里")
        ]
        dialog._index = 0
        dialog._score = 0
        dialog._show_case()
        dialog._line_choices[1].setChecked(True)
        dialog._check()
        assert dialog._score == 1
        assert "找对 1/1" in dialog._progress.text()
        dialog._check()
        assert dialog._index == 0
        assert dialog._score == 0
    finally:
        dialog.close()
