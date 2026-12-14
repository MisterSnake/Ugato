"""The Elo ladder: players that sample their moves as production does, and a
round-robin runner that rates them per board-size bucket."""

import itertools
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch

from ugato_training.elo import GameResult, bucket_of, ratings_by_bucket
from ugato_training.encoding import encode_games
from ugato_training.engine import Games
from ugato_training.gate import Player, match_schedule, play_match
from ugato_training.sampling import SamplingSettings, sample_move
from ugato_training.search import Evaluator
from ugato_training.symmetry import Symmetry, policy_back, symmetries, transform_planes


class RandomPlayer:
    """The anchor of the ladder: a uniformly random legal move or choice."""

    def __init__(self, generator: torch.Generator) -> None:
        self.generator = generator

    def __call__(self, games: Games) -> torch.Tensor:
        legal = games.legal_marks().double()
        pending = games.pending.double()
        actions = torch.zeros(games.batch_size, dtype=torch.int64)
        for index in range(games.batch_size):
            if games.choosing[index]:
                count = int(pending[index].sum())
                actions[index] = int(torch.randint(count, (1,), generator=self.generator))
            else:
                actions[index] = int(torch.multinomial(legal[index], 1, generator=self.generator))
        return actions


class ModelPlayer:
    """A model that plays as a production level: a random symmetry for each
    evaluation, its bucket's opening temperature for its first marks, then
    the near-best band. A choice is made from the value of each candidate.

    The marks of a batch are evaluated together, one network call per board
    size. Each game draws one seed from the player's generator and makes its
    own random choices from it, so a game gets the same move in a batch as
    alone."""

    def __init__(
        self,
        evaluator: Evaluator,
        settings: dict[str, SamplingSettings],
        generator: torch.Generator,
    ) -> None:
        self.evaluator = evaluator
        self.settings = settings
        self.generator = generator

    def __call__(self, games: Games) -> torch.Tensor:
        batch = games.batch_size
        actions = torch.zeros(batch, dtype=torch.int64)
        seeds = torch.randint(2**62, (batch,), generator=self.generator).tolist()
        marking: dict[tuple[int, int], list[tuple[int, Symmetry, torch.Generator]]] = {}
        for index in range(batch):
            generator = torch.Generator().manual_seed(seeds[index])
            size = games.board_size(index)
            if games.choosing[index]:
                actions[index] = self._choose(games.select(index), generator)
            else:
                marking.setdefault(size, []).append((index, _random_symmetry(*size, generator), generator))
        if marking:
            self._mark(games, marking, actions)
        return actions

    def _mark(
        self,
        games: Games,
        marking: dict[tuple[int, int], list[tuple[int, Symmetry, torch.Generator]]],
        actions: torch.Tensor,
    ) -> None:
        """Fill in `actions` for the games of `marking`, grouped by board size."""
        # Planes of a padded batch, cropped, are those of each board alone.
        planes = encode_games(games)
        legal = games.legal_marks().view_as(games.owner).cpu()
        mover = games.current.view(-1, 1, 1).to(torch.int8)
        own_marks = (games.owner == mover).flatten(1).sum(dim=1).tolist()
        for (height, width), members in marking.items():
            boards = [transform_planes(planes[i, :, :height, :width], s) for i, s, _ in members]
            logits, _ = self.evaluator(torch.stack(boards))
            logits = logits.cpu()
            settings = self.settings[bucket_of(height, width)]
            for row, (index, symmetry, generator) in enumerate(members):
                cell_logits = policy_back(logits[row : row + 1], symmetry, height, width)[0]
                game_legal = legal[index, :height, :width].reshape(-1)
                probabilities = cell_logits.masked_fill(~game_legal, float("-inf")).softmax(dim=0)
                opening = own_marks[index] < settings.opening_moves
                move = sample_move(probabilities, game_legal, settings, opening, generator)
                actions[index] = games.cell_index(*divmod(move, width))

    def _choose(self, game: Games, generator: torch.Generator) -> int:
        """Each candidate scored by the mover's chance to win after it."""
        height, width = game.board_size(0)
        settings = self.settings[bucket_of(height, width)]
        mover = int(game.current[0])
        count = int(game.pending[0].sum())
        scores = torch.zeros(count)
        open_after = []
        for candidate in range(count):
            after = game.select(0)
            after.choose(candidate)
            if after.done[0]:
                winners = after.winners()[0]
                scores[candidate] = 0.0 if not winners[mover] else 1.0 / int(winners.sum())
            else:
                open_after.append((candidate, after))
        if open_after:
            batch = Games.cat([after for _, after in open_after])
            symmetry = _random_symmetry(height, width, generator)
            _, value = self.evaluator(transform_planes(encode_games(batch), symmetry))
            value = value.cpu()
            for row, (candidate, after) in enumerate(open_after):
                seat = (mover - int(after.current[0])) % after.num_players
                scores[candidate] = value[row, seat]
        legal = torch.ones(count, dtype=torch.bool)
        return sample_move(scores, legal, settings, False, generator)


def _random_symmetry(height: int, width: int, generator: torch.Generator) -> Symmetry:
    options = symmetries(height, width)
    return options[int(torch.randint(len(options), (1,), generator=generator))]


def _default_bucket_sizes() -> dict[str, tuple[tuple[int, int], ...]]:
    return {
        "small": ((8, 8), (10, 12), (12, 12)),
        "medium": ((13, 13), (16, 20), (20, 20)),
        "large": ((21, 21), (25, 30), (30, 30)),
    }


@dataclass(frozen=True)
class LadderConfig:
    games_per_pair: int = 20  # per bucket, half from each side
    # None: every pair plays. Else each checkpoint plays the ones this many
    # places after it in training order (see `ladder_cli.sparse_pairs`).
    pair_offsets: tuple[int, ...] | None = None
    bucket_sizes: dict[str, tuple[tuple[int, int], ...]] = field(
        default_factory=_default_bucket_sizes
    )


# Told after each pair and bucket: the two players, the bucket, the seconds it took.
Progress = Callable[[str, str, str, float], None]


def run_ladder(
    players: dict[str, Player],
    config: LadderConfig,
    progress: Progress | None = None,
    pairs: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """A round robin of every pair of players (or only `pairs`) on every
    bucket, and the ratings."""
    results = []
    for first, second in pairs if pairs is not None else itertools.combinations(players, 2):
        for bucket, sizes in config.bucket_sizes.items():
            started = time.monotonic()
            schedule = match_schedule(list(sizes), config.games_per_pair)
            scores = play_match(players[first], players[second], schedule)
            if progress:
                progress(first, second, bucket, time.monotonic() - started)
            results += [
                GameResult(first, second, score, size)
                for score, (size, _) in zip(scores, schedule)
            ]
    return {
        "players": list(players),
        "games": len(results),
        "ratings": ratings_by_bucket(results),
    }


def write_report(report: dict[str, Any], path: Path) -> None:
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
