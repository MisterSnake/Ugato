"""The shared rule cases, run against the server's rules.

The same JSON files run against the training pipeline's tensor engine
(`training/tests/fixtures/rule_cases/`, kept identical to these), so the two
copies of the rules cannot drift apart. See `rule_cases/README.md`.
"""

import json
from pathlib import Path
from random import Random
from typing import Any

import pytest

from app.games.board import Board
from app.games.match import Match
from tests.games.boards import parse_board
from tests.games.matches import begin_play

CASES_DIR = Path(__file__).parent / "rule_cases"

REQUIRED_CASES = {
    "u_opens_up",
    "u_opens_down",
    "u_opens_left",
    "u_opens_right",
    "mark_without_u",
    "mark_at_board_edge",
    "notch_held_by_opponent",
    "two_candidates_choose_first",
    "two_candidates_choose_second",
    "disabled_cells_not_reused",
    "last_mark_fills_board_without_u",
    "last_mark_fills_board_two_us",
}


class _KeepOrder(Random):
    """A random source that leaves the turn order as the case gives it."""

    def shuffle(self, x: Any) -> None:
        return None


def load_cases() -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_DIR.glob("*.json"))
    ]


def build_match(case: dict[str, Any]) -> Match:
    """A match in the case's position, with its first player to move."""
    board = parse_board("/".join(case["board"]))
    match = begin_play(
        Match(case["players"], len(board[0]), len(board), rng=_KeepOrder())
    )
    match.board = board
    match.scores = dict(case["scores"])
    return match


def board_grid(board: Board) -> list[str]:
    """The board in the cases' notation: owner letter, lowercase if disabled."""
    return [
        "".join(
            "."
            if cell is None
            else cell.owner.lower()
            if cell.disabled
            else cell.owner
            for cell in row
        )
        for row in board
    ]


def observe(match: Match) -> dict[str, Any]:
    """The facts a case can expect, in the cases' notation."""
    observed: dict[str, Any] = {
        "board": board_grid(match.board),
        "phase": match.phase.value,
        "candidates": [[list(cell) for cell in u] for u in match.candidates],
        "scores": dict(match.scores),
        "gameOver": match.result is not None,
    }
    if match.result is None:
        observed["currentPlayer"] = match.current_player
    else:
        observed["winners"] = sorted(match.result.winners)
    return observed


def play(match: Match, action: dict[str, Any]) -> None:
    player = match.current_player
    if "mark" in action:
        match.mark(player, *action["mark"])
    else:
        match.choose(player, action["choose"])


def test_the_rule_cases_cover_the_required_situations() -> None:
    names = {case["name"] for case in load_cases()}

    assert REQUIRED_CASES <= names


def test_every_case_file_is_named_after_its_case() -> None:
    for path in CASES_DIR.glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["name"] == path.stem


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["name"])
def test_rule_case(case: dict[str, Any]) -> None:
    match = build_match(case)

    for number, step in enumerate(case["steps"]):
        play(match, step["action"])
        assert observe(match) == step["expect"], f"step {number}"
