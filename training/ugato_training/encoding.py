"""The model input of `ai-model-format`, format version 1.

A position becomes 24 planes seen by the player about to move: seat 0 is that
player, seat 1 the next in turn order, and so on up to seat 4. The backend has
its own copy of this encoder; the shared encoding fixtures hold both to the
same planes.
"""

import torch

from ugato_training.engine import EMPTY, Games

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
LIVE = slice(0, 5)
DISABLED = slice(5, 10)
EMPTY_PLANE = PLANES.index("empty")
LEFT_PLANE = PLANES.index("left")
ON_BOARD_PLANE = PLANES.index("on_board")
CONSTANTS = slice(PLANES.index("present_0"), len(PLANES))


def encode(
    owner: torch.Tensor,
    disabled: torch.Tensor,
    on_board: torch.Tensor,
    scores: torch.Tensor,
    mover: torch.Tensor,
    present: torch.Tensor,
) -> torch.Tensor:
    """float32 [B, 24, H, W] from a batch of positions.

    `owner` holds turn-order seats (or EMPTY), `scores` and `present` are
    [B, P] in turn order, `mover` is the turn-order seat about to move. Every
    plane is 0 off the board, the constant planes included.
    """
    batch, height, width = owner.shape
    players = scores.shape[1]
    device = owner.device
    owner = owner.long()
    taken = (owner != EMPTY) & on_board
    area = on_board.flatten(1).sum(dim=1).float().view(-1, 1)
    # A cell's owner is still in the game.
    owner_present = present.gather(1, owner.clamp(min=0).flatten(1)).view_as(owner)
    owner_present = owner_present & taken

    planes = torch.zeros(batch, len(PLANES), height, width, device=device)
    seats = torch.arange(MAX_SEATS, device=device)
    absolute = (mover.view(-1, 1) + seats.view(1, -1)) % players  # [B, 5]
    seat_used = (seats < players).view(1, -1).expand(batch, -1)
    seat_present = present.gather(1, absolute) & seat_used
    seat_score = scores.gather(1, absolute).float() * seat_used * 5 / area

    is_seat = (owner.unsqueeze(1) == absolute.view(batch, -1, 1, 1)) & seat_used.view(
        batch, -1, 1, 1
    )
    is_seat = is_seat & owner_present.unsqueeze(1)
    planes[:, LIVE] = (is_seat & ~disabled.unsqueeze(1)).float()
    planes[:, DISABLED] = (is_seat & disabled.unsqueeze(1)).float()
    planes[:, EMPTY_PLANE] = ((owner == EMPTY) & on_board).float()
    planes[:, LEFT_PLANE] = (taken & ~owner_present).float()
    planes[:, ON_BOARD_PLANE] = on_board.float()
    fill = taken.flatten(1).sum(dim=1, keepdim=True).float() / area
    constants = torch.cat([seat_present.float(), seat_score, fill], dim=1)
    planes[:, CONSTANTS] = constants.view(batch, -1, 1, 1) * on_board.unsqueeze(1)
    return planes


def encode_games(games: Games) -> torch.Tensor:
    """The engine's games, every player present, seen by their movers."""
    return encode(
        owner=games.owner,
        disabled=games.disabled,
        on_board=games.on_board,
        scores=games.scores,
        mover=games.current,
        present=torch.ones_like(games.scores, dtype=torch.bool),
    )
