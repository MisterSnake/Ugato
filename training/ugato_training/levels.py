"""The difficulty levels: which models play Easy, Medium, Hard and Very Hard.

Each level has a target Elo per bucket, `gap` apart, Very Hard's at the best
candidate's rating, and a range of target +/- `margin` (less than half the
gap, so ranges never overlap). With `relative`, gap and margin are fractions
of each bucket's best rating. A candidate is tried with every sampling
setting of the grid on each bucket; it fits a level when some setting puts it
inside the level's range on every bucket. Levels are filled from Very Hard down,
each with up to `max_ais` models, preferring models far apart in training,
and a model is used by one level only.
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ugato_training.elo import BUCKETS
from ugato_training.sampling import SamplingSettings

LEVELS = ("easy", "medium", "hard", "very_hard")


@dataclass(frozen=True)
class Candidate:
    name: str  # checkpoint id, unique across runs
    model: str  # file name of its export
    run: str
    iteration: int
    final_stage: bool


@dataclass(frozen=True)
class LevelConfig:
    gap: float = 200.0
    margin: float = 60.0
    # With `relative`, gap and margin are fractions of each bucket's best
    # rating (0.1 is 10%), not Elo: the Elo scale of a bucket stretches with
    # strength by a different amount on small and on large boards, so a fixed
    # Elo gap cannot fit one candidate on every bucket.
    relative: bool = False
    max_ais: int = 3
    # The first setting is the strongest; Hard's target is measured with it.
    settings_grid: tuple[SamplingSettings, ...] = (SamplingSettings(),)


@dataclass
class LevelAI:
    model: str
    candidate: str
    settings: dict[str, SamplingSettings]
    elo: dict[str, float]


@dataclass
class LevelTable:
    levels: dict[str, list[LevelAI]] = field(default_factory=dict)
    backup: str = ""


# The Elo of a candidate playing with some settings on a bucket.
Rate = Callable[[Candidate, SamplingSettings, str], float]


def level_ranges(
    best: dict[str, float], config: LevelConfig
) -> dict[str, dict[str, tuple[float, float]]]:
    """Each level's Elo range per bucket, Hard centered on `best`."""
    if config.margin >= config.gap / 2:
        raise ValueError("the margin must be less than half the gap, or ranges overlap")
    ranges: dict[str, dict[str, tuple[float, float]]] = {}
    for steps_down, level in enumerate(reversed(LEVELS)):
        ranges[level] = {}
        for bucket, rating in best.items():
            unit = rating if config.relative else 1.0
            target = rating - steps_down * config.gap * unit
            margin = config.margin * unit
            ranges[level][bucket] = (target - margin, target + margin)
    return ranges


def select_levels(candidates: list[Candidate], rate: Rate, config: LevelConfig) -> LevelTable:
    finals = [c for c in candidates if c.final_stage]
    strongest = config.settings_grid[0]
    best = {bucket: max(rate(c, strongest, bucket) for c in finals) for bucket in BUCKETS}
    ranges = level_ranges(best, config)
    table = LevelTable()
    used: set[str] = set()
    for level in reversed(LEVELS):
        fitting = []
        for c in finals:
            if c.name not in used and (ai := _fit(c, ranges[level], rate, config)):
                fitting.append((c, ai))
        chosen = _spread(fitting, ranges[level], config.max_ais)
        table.levels[level] = [ai for _, ai in chosen]
        used |= {c.name for c, _ in chosen}
    table.levels = {level: table.levels[level] for level in LEVELS}
    table.backup = _backup(finals, used, table, ranges["medium"], rate, strongest)
    return table


def _fit(
    candidate: Candidate,
    ranges: dict[str, tuple[float, float]],
    rate: Rate,
    config: LevelConfig,
) -> LevelAI | None:
    """The candidate with, on each bucket, the setting closest to the level's
    target among those inside its range; None if a bucket has none."""
    settings, elo = {}, {}
    for bucket, (low, high) in ranges.items():
        target = (low + high) / 2
        inside = [
            (abs(rating - target), index, setting, rating)
            for index, setting in enumerate(config.settings_grid)
            if low <= (rating := rate(candidate, setting, bucket)) <= high
        ]
        if not inside:
            return None
        _, _, settings[bucket], elo[bucket] = min(inside, key=lambda item: item[:2])
    return LevelAI(candidate.model, candidate.name, settings, elo)


def _distance(a: Candidate, b: Candidate) -> float:
    """How far apart two candidates are in training: different runs are the
    farthest apart."""
    return math.inf if a.run != b.run else abs(a.iteration - b.iteration)


def _spread(
    fitting: list[tuple[Candidate, LevelAI]],
    ranges: dict[str, tuple[float, float]],
    limit: int,
) -> list[tuple[Candidate, LevelAI]]:
    """Up to `limit` candidates: the closest to the target first, then each
    time the one farthest from those already chosen."""

    def off_target(item: tuple[Candidate, LevelAI]) -> float:
        _, ai = item
        return sum(abs(ai.elo[b] - (low + high) / 2) for b, (low, high) in ranges.items())

    remaining = sorted(fitting, key=lambda item: (off_target(item), item[0].name))
    chosen = remaining[:1]
    remaining = remaining[1:]
    while remaining and len(chosen) < limit:
        farthest = max(
            remaining,
            key=lambda item: (min(_distance(item[0], c) for c, _ in chosen), -off_target(item)),
        )
        chosen.append(farthest)
        remaining.remove(farthest)
    return chosen


def _backup(
    finals: list[Candidate],
    used: set[str],
    table: LevelTable,
    medium: dict[str, tuple[float, float]],
    rate: Rate,
    strongest: SamplingSettings,
) -> str:
    """An unused final candidate closest to Medium's target, standing in for
    any level whose model fails; else a model of Medium, Hard, Very Hard or Easy."""
    spare = [c for c in finals if c.name not in used]
    if spare:

        def off_medium(c: Candidate) -> float:
            return sum(abs(rate(c, strongest, b) - (lo + hi) / 2) for b, (lo, hi) in medium.items())

        return min(spare, key=lambda c: (off_medium(c), c.name)).model
    for level in ("medium", "hard", "very_hard", "easy"):
        if table.levels[level]:
            return table.levels[level][0].model
    raise ValueError("no candidate fits any level")


def _settings_json(settings: SamplingSettings) -> dict[str, float]:
    return {
        "openingMoves": settings.opening_moves,
        "openingTemperature": settings.opening_temperature,
        "band": settings.band,
        "temperature": settings.temperature,
    }


def write_level_table(table: LevelTable, path: Path) -> None:
    """The level table for `add-play-vs-ai`: each level's AIs, then the backup."""
    data: dict[str, object] = {
        level: [
            {
                "model": ai.model,
                "settings": {b: _settings_json(s) for b, s in ai.settings.items()},
                "elo": ai.elo,
            }
            for ai in table.levels[level]
        ]
        for level in LEVELS
    }
    data["backup"] = table.backup
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

