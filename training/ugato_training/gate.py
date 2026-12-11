"""Evaluation matches and the promotion gate.

A candidate becomes the current best only if it scores more than 55% of an
evaluation match against it, with sides and board sizes balanced. Both play
with the network alone and production's sampling, as production plays.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import torch

from ugato_training.engine import Games
from ugato_training.sampling import SamplingSettings

# A player gives, for every game of a batch, the cell to mark (in the batch's
# layout) or, in a choose phase, the candidate to choose.
Player = Callable[[Games], torch.Tensor]
Schedule = list[tuple[tuple[int, int], bool]]  # (board size, candidate moves first)


def _opening_sampling() -> SamplingSettings:
    # Sampled first marks make the games differ: two networks alone would
    # otherwise replay the same game for each size and side.
    return SamplingSettings(opening_moves=3, opening_temperature=1.0)


@dataclass(frozen=True)
class GateConfig:
    games: int = 200
    threshold: float = 0.55
    sizes: tuple[tuple[int, int], ...] = ((8, 8),)
    sampling: SamplingSettings = field(default_factory=_opening_sampling)


@dataclass
class Decision:
    score: float  # the candidate's share of the points
    promoted: bool
    results: list[float] = field(repr=False)


def match_schedule(sizes: list[tuple[int, int]], games: int) -> Schedule:
    """Every size in turn, each pairing played once from each side."""
    return [(sizes[(i // 2) % len(sizes)], i % 2 == 0) for i in range(games)]


def play_out(candidate: Player, best: Player, schedule: Schedule) -> tuple[Games, torch.Tensor]:
    """The finished games of a match, and the candidate's seat in each."""
    games = Games.new([size for size, _ in schedule], num_players=2)
    candidate_seat = torch.tensor([0 if first else 1 for _, first in schedule])
    while not games.done.all():
        for player, is_candidate in ((candidate, True), (best, False)):
            to_move = ~games.done & ((games.current == candidate_seat) == is_candidate)
            if to_move.any():
                _play_turns(games, player, to_move.nonzero().flatten().tolist())
    return games, candidate_seat


def match_points(games: Games, candidate_seat: torch.Tensor) -> list[float]:
    """The candidate's points in each finished game: 1 for a win, 0.5 for a draw."""
    winners = games.winners()
    results = []
    for index, seat in enumerate(candidate_seat.tolist()):
        if not winners[index, seat]:
            results.append(0.0)
        else:
            results.append(1.0 if winners[index].sum() == 1 else 0.5)
    return results


def play_match(candidate: Player, best: Player, schedule: Schedule) -> list[float]:
    """The candidate's points in each game: 1 for a win, 0.5 for a draw."""
    return match_points(*play_out(candidate, best, schedule))


def _play_turns(games: Games, player: Player, indexes: list[int]) -> None:
    """Let the player move in the given games of the batch."""
    part = Games.cat([games.select(i) for i in indexes])
    actions = player(part)
    marks = torch.zeros(games.batch_size, dtype=torch.int64)
    choices = torch.zeros(games.batch_size, dtype=torch.int64)
    marking = torch.zeros(games.batch_size, dtype=torch.bool)
    choosing = torch.zeros(games.batch_size, dtype=torch.bool)
    for row, index in enumerate(indexes):
        if part.choosing[row]:
            choices[index], choosing[index] = actions[row], True
        else:
            cell_row, cell_col = divmod(int(actions[row]), part.width)
            marks[index], marking[index] = games.cell_index(cell_row, cell_col), True
    games.mark(marks, active=marking)
    games.choose(choices, active=choosing)


class Gate:
    def __init__(
        self,
        config: GateConfig,
        match: Callable[[Player, Player, Schedule], list[float]] = play_match,
    ) -> None:
        self.config = config
        self.match = match

    def decide(
        self, candidate: Player, best: Player, sizes: list[tuple[int, int]] | None = None
    ) -> Decision:
        """Play the match, on `sizes` if given, else on the configured sizes."""
        schedule = match_schedule(sizes or list(self.config.sizes), self.config.games)
        results = self.match(candidate, best, schedule)
        score = sum(results) / len(results)
        return Decision(score, score > self.config.threshold, results)
