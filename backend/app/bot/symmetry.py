"""Policy indexes and the symmetries of the board, as the training pipeline has them.

A policy row has one entry per cell, row-major: the cell at (row, col) has
index `row * W + col`. A square board has 8 symmetries (turns and flips), any
other board 4 (the two flips and the half turn), since a quarter turn would
change its shape.
"""

from typing import NamedTuple

import numpy as np


class Symmetry(NamedTuple):
    transpose: bool
    flip_rows: bool
    flip_cols: bool


_FLIPS = [
    Symmetry(False, False, False),
    Symmetry(False, True, False),
    Symmetry(False, False, True),
    Symmetry(False, True, True),
]
_SQUARE = _FLIPS + [Symmetry(True, flip.flip_rows, flip.flip_cols) for flip in _FLIPS]


def cell_index(row: int, col: int, width: int) -> int:
    return row * width + col


def index_cell(index: int, width: int) -> tuple[int, int]:
    return divmod(index, width)


def symmetries(height: int, width: int) -> list[Symmetry]:
    return list(_SQUARE if height == width else _FLIPS)


def transform_planes(
    planes: np.ndarray, symmetry: Symmetry, inverse: bool = False
) -> np.ndarray:
    """Apply a symmetry (or undo it) to the last two dimensions, rows and cols."""
    if symmetry.transpose and not inverse:
        planes = np.swapaxes(planes, -1, -2)
    if symmetry.flip_rows:
        planes = np.flip(planes, -2)
    if symmetry.flip_cols:
        planes = np.flip(planes, -1)
    if symmetry.transpose and inverse:
        planes = np.swapaxes(planes, -1, -2)
    return np.ascontiguousarray(planes)


def policy_back(
    policy: np.ndarray, symmetry: Symmetry, height: int, width: int
) -> np.ndarray:
    """[H * W] scores of a transformed position, moved back onto the original
    position's cells."""
    # Only square boards are transposed, so the transformed shape is the same.
    grid = policy.reshape(height, width)
    return transform_planes(grid, symmetry, inverse=True).reshape(-1)
