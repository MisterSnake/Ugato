"""The game rules as tensors, for many games at once.

It must give the same results as `backend/app/games/board.py` and `match.py`;
the shared rule cases in `tests/fixtures/rule_cases/` hold both to that.

A batch of games shares one padded board size. Cells outside a game's real
board are off the board (`on_board` False) and never hold a mark. Seats are
indexes in the turn order: seat 0 moves first.
"""

from dataclasses import dataclass

import torch
import torch.nn.functional as F

EMPTY = -1

# The U pentomino as (row, col) offsets from its bounding box's top-left
# corner, once for each side it opens to. The order of the shapes and of their
# offsets is the server's (`board.U_SHAPES`), and it fixes the candidates' order.
U_SHAPES: tuple[tuple[tuple[int, int], ...], ...] = (
    ((0, 0), (0, 2), (1, 0), (1, 1), (1, 2)),  # opens up
    ((0, 0), (0, 1), (0, 2), (1, 0), (1, 2)),  # opens down
    ((0, 0), (0, 1), (1, 1), (2, 0), (2, 1)),  # opens left
    ((0, 0), (0, 1), (1, 0), (2, 0), (2, 1)),  # opens right
)


def _kernels() -> torch.Tensor:
    """One 3x3 kernel per shape: 1 on its cells, 0 elsewhere (the notch too)."""
    kernels = torch.zeros(len(U_SHAPES), 1, 3, 3)
    for shape, cells in enumerate(U_SHAPES):
        for row, col in cells:
            kernels[shape, 0, row, col] = 1
    return kernels


KERNELS = _kernels()

# Every placement of a U through one cell, in the server's order: for each
# shape, each of its cells put on the marked cell. PLACEMENT_SHAPE is the
# shape; PLACEMENT_OFFSET the marked cell's offset from the top-left corner.
PLACEMENT_SHAPE = torch.tensor(
    [shape for shape, cells in enumerate(U_SHAPES) for _ in cells]
)
PLACEMENT_OFFSET = torch.tensor([cell for cells in U_SHAPES for cell in cells])
SHAPE_CELLS = torch.tensor(U_SHAPES)
PLACEMENTS = len(PLACEMENT_SHAPE)


@dataclass
class Games:
    owner: torch.Tensor  # int8 [B, H, W]: seat of the cell's mark, or EMPTY
    disabled: torch.Tensor  # bool [B, H, W]: the cell already scored
    on_board: torch.Tensor  # bool [B, H, W]
    scores: torch.Tensor  # int64 [B, P]
    current: torch.Tensor  # int64 [B]: seat to move
    # The choose phase: the cell just marked and which placements through it
    # are the candidates. No placement is pending in the mark phase.
    pending_cell: torch.Tensor  # int64 [B]
    pending: torch.Tensor  # bool [B, PLACEMENTS]
    done: torch.Tensor  # bool [B]

    @classmethod
    def from_position(
        cls,
        owner: torch.Tensor,
        disabled: torch.Tensor,
        scores: torch.Tensor,
        current: int,
    ) -> "Games":
        """A batch of one game, in the mark phase, from its [H, W] cells and
        [P] scores."""
        games = cls.new([tuple(owner.shape)], num_players=len(scores))
        games.owner[0] = owner
        games.disabled[0] = disabled
        games.scores[0] = scores
        games.current[0] = current
        return games

    @classmethod
    def new(
        cls,
        sizes: list[tuple[int, int]],
        num_players: int,
        device: torch.device | str | None = None,
    ) -> "Games":
        """Empty games of the given (height, width), padded to the largest,
        with seat 0 to move."""
        batch = len(sizes)
        height = max(h for h, _ in sizes)
        width = max(w for _, w in sizes)
        on_board = torch.zeros(batch, height, width, dtype=torch.bool, device=device)
        for index, (h, w) in enumerate(sizes):
            on_board[index, :h, :w] = True
        return cls(
            owner=torch.full_like(on_board, EMPTY, dtype=torch.int8),
            disabled=torch.zeros_like(on_board),
            on_board=on_board,
            scores=torch.zeros(batch, num_players, dtype=torch.int64, device=device),
            current=torch.zeros(batch, dtype=torch.int64, device=device),
            pending_cell=torch.zeros(batch, dtype=torch.int64, device=device),
            pending=torch.zeros(batch, PLACEMENTS, dtype=torch.bool, device=device),
            done=torch.zeros(batch, dtype=torch.bool, device=device),
        )

    @classmethod
    def cat(cls, parts: list["Games"]) -> "Games":
        """One batch of all the games of `parts`, padded to the largest board."""
        height = max(part.owner.shape[1] for part in parts)
        width = max(part.width for part in parts)

        def pad(tensor: torch.Tensor, value: int | bool) -> torch.Tensor:
            extra = (0, width - tensor.shape[2], 0, height - tensor.shape[1])
            return torch.nn.functional.pad(tensor, extra, value=value)

        return cls(
            owner=torch.cat([pad(p.owner, EMPTY) for p in parts]),
            disabled=torch.cat([pad(p.disabled, False) for p in parts]),
            on_board=torch.cat([pad(p.on_board, False) for p in parts]),
            scores=torch.cat([p.scores for p in parts]),
            current=torch.cat([p.current for p in parts]),
            pending_cell=torch.cat(
                [_reindex(p.pending_cell, p.width, width) for p in parts]
            ),
            pending=torch.cat([p.pending for p in parts]),
            done=torch.cat([p.done for p in parts]),
        )

    def select(self, index: int) -> "Games":
        """A copy of one game as a batch of one, cropped to its real board."""
        height, width = self.board_size(index)
        return Games(
            owner=self.owner[index : index + 1, :height, :width].clone(),
            disabled=self.disabled[index : index + 1, :height, :width].clone(),
            on_board=self.on_board[index : index + 1, :height, :width].clone(),
            scores=self.scores[index : index + 1].clone(),
            current=self.current[index : index + 1].clone(),
            pending_cell=_reindex(self.pending_cell[index : index + 1], self.width, width),
            pending=self.pending[index : index + 1].clone(),
            done=self.done[index : index + 1].clone(),
        )

    def legal_marks(self) -> torch.Tensor:
        """bool [B, H * W]: the cells the mover may mark (none while a game
        is choosing or over)."""
        can_mark = ~self.done & ~self.choosing
        return (self.empty_cells() & can_mark.view(-1, 1, 1)).flatten(1)

    @property
    def num_players(self) -> int:
        return self.scores.shape[1]

    @property
    def choosing(self) -> torch.Tensor:
        """bool [B]: the game is in the choose phase."""
        return self.pending.any(dim=1)

    def mark(self, cells: torch.Tensor | int, active: torch.Tensor | None = None) -> None:
        """The mover of each active game marks its cell, which must be legal.

        One complete U scores at once; several start the choose phase.
        """
        cells = self._per_game(cells)
        active = self._as_active(active)
        batch = torch.arange(self.batch_size, device=cells.device)
        rows = torch.div(cells, self.width, rounding_mode="floor")
        cols = cells % self.width
        mover = self.current.to(torch.int8)
        self.owner[batch, rows, cols] = torch.where(
            active, mover, self.owner[batch, rows, cols]
        )
        mask = self.placement_mask(cells) & active.view(-1, 1)
        found = mask.sum(dim=1)
        several = found > 1
        self.pending = torch.where(several.view(-1, 1), mask, self.pending)
        self.pending_cell = torch.where(several, cells, self.pending_cell)
        self._score(cells, mask, found == 1)
        self._end_turn(active & ~several)

    def choose(self, index: torch.Tensor | int, active: torch.Tensor | None = None) -> None:
        """The mover of each active game in the choose phase scores the
        candidate at `index` (in the server's order), which must exist."""
        active = self._as_active(active) & self.choosing
        index = self._per_game(index)
        rank = self.pending.cumsum(dim=1) - 1
        chosen = self.pending & (rank == index.view(-1, 1))
        self._score(self.pending_cell, chosen, active)
        self.pending = self.pending & ~active.view(-1, 1)
        self._end_turn(active)

    def _score(
        self, cells: torch.Tensor, placements: torch.Tensor, scoring: torch.Tensor
    ) -> None:
        """Score the one placement chosen in each scoring game."""
        if not scoring.any():
            return
        device = cells.device
        games = scoring.nonzero().flatten()
        chosen = placements[games].float().argmax(dim=1)
        rows = torch.arange(len(games), device=device)
        corners = self._corners(cells[games])[rows, chosen]
        shape_cells = SHAPE_CELLS.to(device)[PLACEMENT_SHAPE.to(device)[chosen]]
        u_cells = corners.view(-1, 1, 2) + shape_cells
        self.disabled[games.view(-1, 1), u_cells[..., 0], u_cells[..., 1]] = True
        self.scores[games, self.current[games]] += 1

    def _end_turn(self, ending: torch.Tensor) -> None:
        """End the game if its board is full, or else pass the turn on."""
        full = ~self.empty_cells().flatten(1).any(dim=1)
        self.done = self.done | (ending & full)
        passing = ending & ~full
        self.current = torch.where(
            passing, (self.current + 1) % self.num_players, self.current
        )

    def empty_cells(self) -> torch.Tensor:
        """bool [B, H, W]: the empty cells of each real board."""
        return (self.owner == EMPTY) & self.on_board

    def winners(self) -> torch.Tensor:
        """bool [B, P]: the seats with the highest score."""
        best = self.scores.max(dim=1, keepdim=True).values
        return self.scores == best

    def pending_candidates(self) -> list[list[list[list[int]]]]:
        """For each game, the candidates of its pending choice (or none), each
        as its [row, col] cells, in the server's order."""
        return [
            self._placement_cells(self.pending_cell[game : game + 1], mask)
            for game, mask in enumerate(self.pending)
        ]

    def _as_active(self, active: torch.Tensor | None) -> torch.Tensor:
        if active is None:
            return torch.ones(self.batch_size, dtype=torch.bool, device=self.owner.device)
        return active.to(self.owner.device)

    @property
    def batch_size(self) -> int:
        return self.owner.shape[0]

    @property
    def width(self) -> int:
        """The padded width of the batch."""
        return self.owner.shape[2]

    def board_size(self, index: int) -> tuple[int, int]:
        """The real height and width of one game."""
        rows = self.on_board[index].any(dim=1).sum()
        cols = self.on_board[index].any(dim=0).sum()
        return int(rows), int(cols)

    def cell_index(self, row: int, col: int) -> int:
        return row * self.width + col

    def complete_us(self) -> torch.Tensor:
        """bool [B, 4, H, W]: a U of the mover's live cells with that shape and
        its top-left corner on that cell."""
        live = (
            (self.owner == self.current.view(-1, 1, 1).to(torch.int8))
            & ~self.disabled
            & self.on_board
        )
        # Padding right and below lets the window of a corner run off the board.
        padded = F.pad(live.unsqueeze(1).float(), (0, 2, 0, 2))
        counts = F.conv2d(padded, KERNELS.to(padded.device))
        return counts == len(U_SHAPES[0])

    def placement_mask(self, cells: torch.Tensor) -> torch.Tensor:
        """bool [B, PLACEMENTS]: which placements through each game's cell are
        complete Us of the mover, in the server's order."""
        corners = self._corners(cells)
        valid = (corners >= 0).all(dim=2)
        corners = corners.clamp(min=0)
        complete = self.complete_us()
        batch = torch.arange(self.batch_size, device=cells.device).view(-1, 1)
        shape = PLACEMENT_SHAPE.to(cells.device).view(1, -1)
        return valid & complete[batch, shape, corners[..., 0], corners[..., 1]]

    def u_candidates(self, cells: torch.Tensor | int) -> list[list[list[list[int]]]]:
        """For each game, the complete Us of the mover through its cell, each as
        its [row, col] cells, in the server's order."""
        cells = self._per_game(cells)
        mask = self.placement_mask(cells)
        return [
            self._placement_cells(cells[game : game + 1], mask[game])
            for game in range(self.batch_size)
        ]

    def _placement_cells(
        self, cell: torch.Tensor, mask: torch.Tensor
    ) -> list[list[list[int]]]:
        """The [row, col] cells of the placements in `mask` through one cell."""
        corners = self._corners(cell)[0]
        us = []
        for placement in mask.nonzero().flatten().tolist():
            top, left = corners[placement].tolist()
            shape = int(PLACEMENT_SHAPE[placement])
            us.append([[top + r, left + c] for r, c in U_SHAPES[shape]])
        return us

    def _per_game(self, values: torch.Tensor | int) -> torch.Tensor:
        """int64 [B]: one value per game, the same for all if given an int."""
        if isinstance(values, int):
            values = torch.full((self.batch_size,), values, dtype=torch.int64)
        return values.to(self.owner.device)

    def _corners(self, cells: torch.Tensor) -> torch.Tensor:
        """int64 [B, PLACEMENTS, 2]: the top-left corner of each placement."""
        rows = torch.div(cells, self.width, rounding_mode="floor")
        cols = cells % self.width
        marked = torch.stack([rows, cols], dim=1).view(-1, 1, 2)
        return marked - PLACEMENT_OFFSET.to(cells.device).view(1, -1, 2)


def _reindex(cells: torch.Tensor, old_width: int, new_width: int) -> torch.Tensor:
    """Row-major cell indexes moved from one board width to another."""
    rows = torch.div(cells, old_width, rounding_mode="floor")
    return rows * new_width + cells % old_width
