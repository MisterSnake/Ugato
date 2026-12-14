"""Elo ratings from match results, separately per board-size bucket.

Ratings are the maximum-likelihood fit of the Elo (Bradley-Terry) model, with
draws as half points, the uniform random player fixed at 0. Every other player
gets a small virtual draw against the random player, so a player who never
lost still gets a finite rating.
"""

import math
from collections import defaultdict
from dataclasses import dataclass

ANCHOR = "random"
BUCKETS: dict[str, tuple[int, int]] = {"small": (8, 12), "medium": (13, 20), "large": (21, 30)}
# A fifth of a draw against the random player: enough for a finite rating of a player
# who never lost. A full draw per player pulls every player toward 0, and along a long
# chain of players those pulls add up (about -120 Elo at the end of 24 links).
PRIOR_DRAWS = 0.2
CONVERGED = 1e-7  # largest change of a log strength between two rounds


@dataclass(frozen=True)
class GameResult:
    first: str
    second: str
    score: float  # the first player's points: 1, 0.5 or 0
    size: tuple[int, int]  # (height, width)


def bucket_of(height: int, width: int) -> str:
    """A board's bucket, by its larger side (smaller boards count as small)."""
    side = max(height, width)
    return next(name for name, (_, high) in BUCKETS.items() if side <= high or name == "large")


def ratings(games: list[GameResult], iterations: int = 200_000) -> dict[str, float]:
    """The Elo rating of every player in `games` and of the random player.
    Iterates until the ratings stop moving, or `iterations` rounds: a long chain
    of players (each playing only its neighbours) needs thousands of rounds."""
    points: dict[str, float] = defaultdict(float)
    played: dict[tuple[str, str], float] = defaultdict(float)
    players = {ANCHOR}
    for game in games:
        players |= {game.first, game.second}
        points[game.first] += game.score
        points[game.second] += 1 - game.score
        played[game.first, game.second] += 1
        played[game.second, game.first] += 1
    for player in players - {ANCHOR}:
        points[player] += PRIOR_DRAWS / 2
        points[ANCHOR] += PRIOR_DRAWS / 2
        played[player, ANCHOR] += PRIOR_DRAWS
        played[ANCHOR, player] += PRIOR_DRAWS

    # Minorization-maximization (Hunter, 2004) on strengths 10 ** (rating / 400).
    strength = dict.fromkeys(players, 1.0)
    opponents = defaultdict(list)
    for (player, opponent), count in played.items():
        opponents[player].append((opponent, count))
    for _ in range(iterations):
        largest_change = 0.0
        for player in players - {ANCHOR}:
            denominator = sum(
                count / (strength[player] + strength[opponent])
                for opponent, count in opponents[player]
            )
            updated = points[player] / denominator
            largest_change = max(largest_change, abs(math.log(updated / strength[player])))
            strength[player] = updated
        if largest_change < CONVERGED:
            break
    return {
        player: 0.0 if player == ANCHOR else 400 * math.log10(strength[player])
        for player in players
    }


def ratings_by_bucket(games: list[GameResult]) -> dict[str, dict[str, float]]:
    """`ratings` for each bucket that has games."""
    grouped: dict[str, list[GameResult]] = defaultdict(list)
    for game in games:
        grouped[bucket_of(*game.size)].append(game)
    return {bucket: ratings(grouped[bucket]) for bucket in BUCKETS if bucket in grouped}
