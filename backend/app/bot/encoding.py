"""The model input of `ai-model-format`, format version 1, from a match.

A position becomes 24 planes seen by the player about to move: seat 0 is that
player, seat 1 the next in turn order, and so on up to seat 4. It mirrors the
training pipeline's encoder; both run the shared encoding fixtures.
"""

from collections.abc import Collection, Mapping, Sequence

import numpy as np

from app.games.board import Board

FORMAT_VERSION = 1
MAX_SEATS = 5

PLANES: tuple[str, ...] = (
    *(f"live_{seat}" for seat in range(MAX_SEATS)),
    *(f"disabled_{seat}" for seat in range(MAX_SEATS)),
    "empty",
    "left",
    "on_board",
    *(f"present_{seat}" for seat in range(MAX_SEATS)),
    *(f"score_{seat}" for seat in range(MAX_SEATS)),
    "fill_ratio",
)
LIVE = 0
DISABLED = MAX_SEATS
EMPTY_PLANE = PLANES.index("empty")
LEFT_PLANE = PLANES.index("left")
ON_BOARD_PLANE = PLANES.index("on_board")
PRESENT = PLANES.index("present_0")
SCORE = PLANES.index("score_0")
FILL_PLANE = PLANES.index("fill_ratio")


def encode(
    board: Board,
    turn_order: Sequence[str],
    mover: str,
    scores: Mapping[str, int],
    left: Collection[str],
) -> np.ndarray:
    """float32 [24, H, W]: the position seen by `mover`.

    `turn_order` is the full turn order, players who left included.
    """
    height, width = len(board), len(board[0])
    players = len(turn_order)
    area = height * width
    planes = np.zeros((len(PLANES), height, width), dtype=np.float32)
    start = turn_order.index(mover)
    # The turn-order seat of each relative seat, for the seats in use.
    seat_of = {
        turn_order[(start + relative) % players]: relative
        for relative in range(min(players, MAX_SEATS))
    }
    taken = 0
    for row, cells in enumerate(board):
        for col, cell in enumerate(cells):
            if cell is None:
                planes[EMPTY_PLANE, row, col] = 1
                continue
            taken += 1
            if cell.owner in left:
                planes[LEFT_PLANE, row, col] = 1
                continue
            base = DISABLED if cell.disabled else LIVE
            planes[base + seat_of[cell.owner], row, col] = 1
    planes[ON_BOARD_PLANE] = 1
    for name, relative in seat_of.items():
        planes[PRESENT + relative] = name not in left
        planes[SCORE + relative] = scores[name] * 5 / area
    planes[FILL_PLANE] = taken / area
    return planes
