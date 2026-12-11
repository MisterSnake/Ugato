"""Fake models with chosen outputs, for tests of the AI player's decisions."""

import numpy as np

LIVE_0 = 0  # plane of the mover's live cells


class NeighbourModel:
    """Prefers the cells with the most live neighbours (up, down, left, right)
    of the player to move, so its choice does not depend on the symmetry the
    board is seen through. Every position gets `value`, or the batch's
    `values` in order.

    `boards` records every batch it was asked to run.
    """

    def __init__(
        self, value: list[float] | None = None, values: list[list[float]] | None = None
    ) -> None:
        self.value = value or [0.4, 0.4, 0, 0, 0, 0.2]
        self.values = values
        self.boards: list[np.ndarray] = []

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        self.boards.append(boards)
        batch, _, height, width = boards.shape
        own = np.pad(boards[:, LIVE_0], ((0, 0), (1, 1), (1, 1)))
        neighbours = (
            own[:, :-2, 1:-1] + own[:, 2:, 1:-1] + own[:, 1:-1, :-2] + own[:, 1:-1, 2:]
        )
        logits = (5.0 * neighbours).reshape(batch, height * width).astype(np.float32)
        if self.values is not None:
            value = np.array(self.values[:batch], dtype=np.float32)
        else:
            value = np.tile(np.array(self.value, dtype=np.float32), (batch, 1))
        return logits, value


class TakenFavourite:
    """Prefers the same index whatever the board, even a cell that is taken."""

    def __init__(self, index: int) -> None:
        self.index = index

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        batch, _, height, width = boards.shape
        logits = np.zeros((batch, height * width), dtype=np.float32)
        logits[:, self.index] = 50.0
        return logits, np.tile(np.array([0.4, 0.4, 0, 0, 0, 0.2], np.float32), (batch, 1))


class BrokenModel:
    """Fails every time it runs."""

    def __init__(self) -> None:
        self.calls = 0

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        self.calls += 1
        raise RuntimeError("broken model")


class SlowModel:
    """Takes `seconds` before answering like `inner`."""

    def __init__(self, seconds: float, inner=None) -> None:
        import time

        self._sleep = time.sleep
        self.seconds = seconds
        self.inner = inner or TakenFavourite(0)

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        self._sleep(self.seconds)
        return self.inner.run(boards)
