"""The AI player's two decisions: which cell to mark and which U to choose.

They work on a `Position`, a copy of the match taken on the event loop, so they
can run on another thread while the match goes on changing.
"""

from dataclasses import dataclass
from random import Random

import numpy as np

from app.bot.encoding import encode
from app.bot.models import Model
from app.bot.sampling import SamplingSettings, sample_move, softmax
from app.bot.symmetry import index_cell, policy_back, symmetries, transform_planes
from app.games.board import Board, Cell, Shape
from app.games.match import Match

DRAW = 5  # index of the draw in the value output


@dataclass(frozen=True)
class Position:
    """What a decision needs of a match, copied when the AI's turn begins."""

    board: Board
    turn_order: tuple[str, ...]
    scores: dict[str, int]
    left: frozenset[str]
    player: str  # the AI player, who is to move
    candidates: tuple[Shape, ...]

    @classmethod
    def of(cls, match: Match, player: str) -> "Position":
        return cls(
            board=[list(row) for row in match.board],
            turn_order=tuple(match.turn_order),
            scores=dict(match.scores),
            left=frozenset(match.left),
            player=player,
            candidates=tuple(match.candidates),
        )

    @property
    def height(self) -> int:
        return len(self.board)

    @property
    def width(self) -> int:
        return len(self.board[0])

    def empty_cells(self) -> np.ndarray:
        """bool [H * W]: the cells that can be marked."""
        return np.array([cell is None for row in self.board for cell in row])

    def next_player(self) -> str:
        """Who moves after the AI player, among the players still in."""
        order = self.turn_order
        start = order.index(self.player)
        for step in range(1, len(order) + 1):
            name = order[(start + step) % len(order)]
            if name not in self.left:
                return name
        return self.player


def _run(model: Model, boards: np.ndarray, rng: Random) -> tuple[np.ndarray, np.ndarray]:
    """The model's outputs for [B, 24, H, W] boards seen through one random
    symmetry; the policy comes back onto the original cells."""
    _, _, height, width = boards.shape
    symmetry = rng.choice(symmetries(height, width))
    logits, value = model.run(transform_planes(boards, symmetry))
    back = np.stack([policy_back(row, symmetry, height, width) for row in logits])
    return back, value


def decide_mark(
    position: Position,
    model: Model,
    settings: SamplingSettings,
    opening: bool,
    rng: Random,
) -> tuple[int, int]:
    """The (row, col) to mark: the policy over the empty cells, sampled."""
    planes = encode(
        position.board, position.turn_order, position.player, position.scores, position.left
    )
    logits, _ = _run(model, planes[None], rng)
    legal = position.empty_cells()
    probabilities = softmax(logits[0], legal)
    index = sample_move(probabilities, legal, settings, opening, rng)
    return index_cell(index, position.width)


def decide_choice(
    position: Position, model: Model, settings: SamplingSettings, rng: Random
) -> int:
    """The index of the U to choose: the one after which the AI's expected
    result is best (a win 1, a draw 0.5), sampled within the near-best band.

    After each candidate the turn passes, so the position is seen by the next
    player. A candidate that ends the game is judged by its real result.
    """
    values = np.zeros(len(position.candidates))
    pending: list[tuple[int, np.ndarray]] = []
    mover = position.next_player()
    for index, u in enumerate(position.candidates):
        board, scores = _apply(position, u)
        if all(cell is not None for row in board for cell in row):
            values[index] = _final_result(position, scores)
            continue
        planes = encode(board, position.turn_order, mover, scores, position.left)
        pending.append((index, planes))
    if pending:
        _, value = _run(model, np.stack([planes for _, planes in pending]), rng)
        seat = _relative_seat(position, mover)
        for row, (index, _) in enumerate(pending):
            values[index] = value[row, seat] + 0.5 * value[row, DRAW]
    legal = np.ones(len(values), dtype=bool)
    return sample_move(values, legal, settings, opening=False, rng=rng)


def _apply(position: Position, u: Shape) -> tuple[Board, dict[str, int]]:
    board = [list(row) for row in position.board]
    for row, col in u:
        board[row][col] = Cell(position.player, disabled=True)
    scores = dict(position.scores)
    scores[position.player] += 1
    return board, scores


def _final_result(position: Position, scores: dict[str, int]) -> float:
    remaining = [name for name in position.turn_order if name not in position.left]
    best = max(scores[name] for name in remaining)
    winners = [name for name in remaining if scores[name] == best]
    if position.player not in winners:
        return 0.0
    return 1.0 if len(winners) == 1 else 0.5


def _relative_seat(position: Position, viewer: str) -> int:
    """The AI player's seat as `viewer` sees the board (seat 0 is the viewer)."""
    order = position.turn_order
    return (order.index(position.player) - order.index(viewer)) % len(order)


def random_mark(position: Position, rng: Random) -> tuple[int, int]:
    """A random empty cell: the last resort when every model fails."""
    empty = np.flatnonzero(position.empty_cells()).tolist()
    return index_cell(rng.choice(empty), position.width)


def random_choice(position: Position, rng: Random) -> int:
    return rng.randrange(len(position.candidates))

