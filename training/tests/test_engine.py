"""The tensor engine against the shared rule cases."""

import pytest

from tests.support import games_from_case, load_rule_cases, observe, play, rule_case

SINGLE_U_CASES = [
    "u_opens_up",
    "u_opens_down",
    "u_opens_left",
    "u_opens_right",
    "mark_at_board_edge",
    "notch_held_by_opponent",
]
NO_U_CASES = ["mark_without_u", "disabled_cells_not_reused"]


def scored_cells(case: dict) -> list[list[int]]:
    """The cells a single-U case's first mark disables, in row-major order."""
    before, after = case["board"], case["steps"][0]["expect"]["board"]
    return [
        [row, col]
        for row, (old, new) in enumerate(zip(before, after))
        for col, (a, b) in enumerate(zip(old, new))
        if b.islower() and not a.islower()
    ]


def found_us(case: dict) -> list[list[list[int]]]:
    """The complete Us the engine finds through the case's first mark."""
    games = games_from_case(case)
    row, col = case["steps"][0]["action"]["mark"]
    games.owner[0, row, col] = 0
    return games.u_candidates(games.cell_index(row, col))[0]


@pytest.mark.parametrize("name", SINGLE_U_CASES)
def test_finds_the_single_complete_u(name: str) -> None:
    case = rule_case(name)

    us = found_us(case)

    assert len(us) == 1
    assert sorted(us[0]) == scored_cells(case)


@pytest.mark.parametrize("name", NO_U_CASES)
def test_finds_no_u(name: str) -> None:
    assert found_us(rule_case(name)) == []


def run_case(case: dict) -> None:
    games = games_from_case(case)
    for number, step in enumerate(case["steps"]):
        play(games, step["action"])
        assert observe(games, 0, case["players"]) == step["expect"], f"step {number}"


@pytest.mark.parametrize("case", load_rule_cases(), ids=lambda case: case["name"])
def test_rule_case(case: dict) -> None:
    run_case(case)
