"""The evaluation of the network alone, as production plays it.

Every `every` iterations the trained network plays, with no search and with
production's sampling, against fixed opponents: the uniform random player and
frozen checkpoints, which stay the same for the whole run. It plays `games`
games per opponent and size bucket, on squares and rectangles, half of them
moving first. Large boards are evaluated even though they are not trained on.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch

from ugato_training.elo import ANCHOR, BUCKETS
from ugato_training.gate import Player, match_points, match_schedule, play_out
from ugato_training.ladder import ModelPlayer, RandomPlayer
from ugato_training.network import Network
from ugato_training.sampling import SamplingSettings


def _opening_sampling() -> SamplingSettings:
    # Sampled first marks make games between networks differ.
    return SamplingSettings(opening_moves=3, opening_temperature=1.0)


@dataclass(frozen=True)
class EvaluationConfig:
    every: int = 10  # iterations between evaluations; 0 turns them off
    games: int = 100  # per opponent and bucket, half of them moving first
    # (height, width) of each bucket, width >= height, the larger side inside it.
    small: tuple[tuple[int, int], ...] = ((8, 8), (8, 10), (10, 12), (12, 12))
    medium: tuple[tuple[int, int], ...] = ((13, 16), (16, 16), (14, 20), (20, 20))
    large: tuple[tuple[int, int], ...] = ((16, 25), (25, 25), (21, 30), (30, 30))
    checkpoints: tuple[str, ...] = ()  # paths of frozen opponents
    sampling: SamplingSettings = field(default_factory=_opening_sampling)


def score_share(mine: list[int], theirs: list[int]) -> float:
    """Points scored over all points scored; 0.5 when nobody scored."""
    total = sum(mine) + sum(theirs)
    return sum(mine) / total if total else 0.5


def load_opponents(config: EvaluationConfig) -> dict[str, Network]:
    """The frozen checkpoints, by file stem."""
    opponents = {}
    for path in config.checkpoints:
        state = torch.load(path, map_location="cpu", weights_only=False)
        network = Network(state["network_config"])
        network.load_state_dict(state["network"])
        opponents[Path(path).stem] = network.eval()
    return opponents


def evaluate(
    network: Any, config: EvaluationConfig, opponents: dict[str, Network], seed: int
) -> dict[str, dict[str, dict[str, Any]]]:
    """The network's results against the random player and each opponent, per
    bucket. Uses its own random generator, so training randomness is not
    affected."""
    generator = torch.Generator().manual_seed(seed)
    settings = dict.fromkeys(BUCKETS, config.sampling)
    network.eval()
    player = ModelPlayer(network.evaluate, settings, generator)
    players: dict[str, Player] = {ANCHOR: RandomPlayer(generator)}
    for name, opponent in opponents.items():
        players[name] = ModelPlayer(opponent.evaluate, settings, generator)
    return {
        name: {
            bucket: _play(player, opponent, list(getattr(config, bucket)), config.games)
            for bucket in BUCKETS
        }
        for name, opponent in players.items()
    }


def _play(player: Player, opponent: Player, sizes: list[tuple[int, int]], count: int) -> dict[str, Any]:
    games, seat = play_out(player, opponent, match_schedule(sizes, count))
    points = match_points(games, seat)
    rows = torch.arange(games.batch_size)
    return {
        "games": count,
        "points": sum(points),
        "wins": points.count(1.0),
        "draws": points.count(0.5),
        "losses": points.count(0.0),
        "score_share": score_share(
            games.scores[rows, seat].tolist(), games.scores[rows, 1 - seat].tolist()
        ),
    }
