"""The AI player's decisions on positions, with fake models."""

from random import Random

from app.bot.decisions import Position, decide_choice, decide_mark, random_mark
from app.bot.sampling import SamplingSettings
from app.games.board import Cell, find_u_candidates
from tests.bot.fakes import NeighbourModel, TakenFavourite
from tests.games.boards import parse_board

NARROW = SamplingSettings(band=0.9, temperature=0.0)


def position(grid: str, candidates=(), scores=None, left=()) -> Position:
    return Position(
        board=parse_board(grid),
        turn_order=("A", "B"),
        scores=scores or {"A": 0, "B": 0},
        left=frozenset(left),
        player="B",
        candidates=tuple(candidates),
    )


# B (the AI player) surrounds (3, 4): the fake prefers it whatever the symmetry.
SURROUNDED = "......../......../....B.../...B.B../....B.../......../......../........"


def test_the_ai_marks_the_cell_its_model_prefers() -> None:
    for seed in range(20):
        assert decide_mark(position(SURROUNDED), NeighbourModel(), NARROW, False, Random(seed)) == (3, 4)


def test_the_ai_never_marks_a_taken_cell_even_when_its_model_prefers_it() -> None:
    taken = position("B......./......../......../......../......../......../......../........")
    for seed in range(20):
        row, col = decide_mark(taken, TakenFavourite(0), NARROW, False, Random(seed))
        assert (row, col) != (0, 0)


def test_the_board_is_seen_by_the_ai_player_as_seat_0() -> None:
    model = NeighbourModel()
    decide_mark(position(SURROUNDED), model, NARROW, False, Random(0))

    (boards,) = model.boards
    assert boards.shape == (1, 24, 8, 8)
    assert boards[0, 0].sum() == 4, "B's four cells are in seat 0's live plane"


def test_the_opening_samples_beyond_the_preferred_cell() -> None:
    # Hot enough to reach past a cell four logits units of 5 ahead.
    opening = SamplingSettings(opening_moves=4, opening_temperature=20.0)
    cells = {
        decide_mark(position(SURROUNDED), NeighbourModel(), opening, True, Random(seed))
        for seed in range(40)
    }
    assert len(cells) > 1


def test_a_random_mark_is_an_empty_cell() -> None:
    full_but_one = position("BBBBBBBB/" * 7 + "BBBBBBB.")
    assert random_mark(full_but_one, Random(0)) == (7, 7)


def two_candidates(grid: str) -> tuple[str, list]:
    board = parse_board(grid)
    row, col = next(
        (r, c) for r, cells in enumerate(grid.split("/")) for c, char in enumerate(cells) if char == "?"
    )
    board[row][col] = Cell("B")
    candidates = find_u_candidates(board, row, col, "B")
    assert len(candidates) == 2
    return grid.replace("?", "B"), candidates


# Marking (1, 2) completes a U opening up on each side of it.
CHOICE = "B.B.B.../BB?BB.../......../......../......../......../......../........"


def test_the_ai_chooses_the_u_after_which_its_opponent_is_least_likely_to_win() -> None:
    grid, candidates = two_candidates(CHOICE)
    # A (the opponent, seat 0 after the choice) wins 0.8 after the first U and
    # 0.1 after the second; B (seat 1) the rest.
    model = NeighbourModel(values=[[0.8, 0.2, 0, 0, 0, 0], [0.1, 0.8, 0, 0, 0, 0.1]])

    for seed in range(10):
        assert decide_choice(position(grid, candidates), model, NARROW, Random(seed)) == 1


def test_each_candidate_is_applied_and_seen_by_the_opponent() -> None:
    grid, candidates = two_candidates(CHOICE)
    model = NeighbourModel()

    decide_choice(position(grid, candidates), model, NARROW, Random(0))

    (boards,) = model.boards
    assert boards.shape[0] == 2, "both candidates in one batch"
    for board, u in zip(boards, candidates):
        # Seen by A, B is seat 1: the U's five cells are B's disabled cells.
        assert board[6].sum() == 5
        assert board[1].sum() == 8 - 5, "B's other live cells"


def test_a_choice_that_ends_the_game_uses_the_real_result() -> None:
    # The mark at (1, 2) fills the board and completes two Us; the rest is A's.
    grid = "/".join(["BABABAAA", "BB?BBAAA"] + ["AAAAAAAA"] * 6)
    played, candidates = two_candidates(grid)
    model = NeighbourModel()

    choice = decide_choice(position(played, candidates, scores={"A": 0, "B": 0}), model, NARROW, Random(0))

    assert choice in (0, 1)
    assert model.boards == [], "no model run for a finished game"
