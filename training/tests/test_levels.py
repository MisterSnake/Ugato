"""Choosing the AIs of each difficulty level from the ladder's ratings."""

import json
from pathlib import Path

import pytest

from ugato_training.levels import (
    LEVELS,
    Candidate,
    LevelConfig,
    level_ranges,
    select_levels,
    write_level_table,
)
from ugato_training.sampling import SamplingSettings

BUCKETS = ("small", "medium", "large")
STRONG = SamplingSettings(band=1.0, temperature=0.0)
LOOSE = SamplingSettings(opening_moves=4, opening_temperature=1.0, band=0.5, temperature=1.0)
GRID = (STRONG, LOOSE)
CONFIG = LevelConfig(gap=200, margin=60, max_ais=3, settings_grid=GRID)


def candidate(iteration: int, run: str = "run1", final: bool = True) -> Candidate:
    name = f"{run}_ckpt_{iteration:05d}"
    return Candidate(name=name, model=f"{name}.onnx", run=run, iteration=iteration, final_stage=final)


def fake_rate(table: dict[str, float | dict[str, float]], loose_cost: float = 0):
    """Ratings by candidate name (one number for every bucket, or one per
    bucket); the loose settings cost `loose_cost` Elo."""

    def rate(c: Candidate, settings: SamplingSettings, bucket: str) -> float:
        rating = table[c.name]
        value = rating[bucket] if isinstance(rating, dict) else rating
        return value - (loose_cost if settings == LOOSE else 0)

    return rate


def test_ranges_are_narrower_than_the_gap_and_never_overlap() -> None:
    ranges = level_ranges({bucket: 900.0 for bucket in BUCKETS}, CONFIG)

    for bucket in BUCKETS:
        spans = sorted(ranges[level][bucket] for level in LEVELS)
        for low, high in spans:
            assert high - low < CONFIG.gap
        for (_, high), (low, _) in zip(spans, spans[1:]):
            assert high < low
    assert ranges["very_hard"]["small"] == (840, 960)
    assert ranges["hard"]["small"] == (640, 760)
    assert ranges["medium"]["small"] == (440, 560)
    assert ranges["easy"]["small"] == (240, 360)


def test_there_are_four_levels_from_easy_to_very_hard() -> None:
    assert LEVELS == ("easy", "medium", "hard", "very_hard")


def test_a_margin_of_half_the_gap_is_refused() -> None:
    with pytest.raises(ValueError):
        level_ranges({"small": 900.0}, LevelConfig(gap=200, margin=100))


def test_only_final_stage_checkpoints_are_candidates() -> None:
    early = candidate(50, final=False)
    late = candidate(300)
    rate = fake_rate({early.name: 900, late.name: 900})

    table = select_levels([early, late], rate, CONFIG)

    models = [ai.model for level in LEVELS for ai in table.levels[level]]
    assert early.model not in models and early.model != table.backup
    assert late.model in models


def test_every_ai_is_inside_its_range_in_every_bucket() -> None:
    names = {i: candidate(i) for i in (50, 60, 100, 200, 300, 400, 500, 600)}
    ratings = {
        names[50].name: 300, names[60].name: 320,
        names[100].name: 500, names[200].name: 520,
        names[300].name: 700, names[400].name: 690,
        names[500].name: 900, names[600].name: 880,
    }

    table = select_levels(list(names.values()), fake_rate(ratings), CONFIG)
    ranges = level_ranges({bucket: 900.0 for bucket in BUCKETS}, CONFIG)

    for level in LEVELS:
        assert table.levels[level], level
        for ai in table.levels[level]:
            for bucket in BUCKETS:
                low, high = ranges[level][bucket]
                assert low <= ai.elo[bucket] <= high
    lowest = {level: min(ai.elo["small"] for ai in table.levels[level]) for level in LEVELS}
    highest = {level: max(ai.elo["small"] for ai in table.levels[level]) for level in LEVELS}
    assert lowest["very_hard"] > highest["hard"]
    assert lowest["hard"] > highest["medium"]
    assert lowest["medium"] > highest["easy"]


def test_settings_are_tuned_per_bucket_to_land_in_the_range() -> None:
    """Too strong for Hard with the strong settings on large boards only:
    the loose settings bring it into the range there."""
    best, middle = candidate(500), candidate(300)
    ratings = {best.name: 900, middle.name: {"small": 700, "medium": 700, "large": 800}}

    table = select_levels([best, middle], fake_rate(ratings, loose_cost=100), CONFIG)

    (ai,) = table.levels["hard"]
    assert ai.model == middle.model
    assert ai.settings["small"] == STRONG
    assert ai.settings["large"] == LOOSE
    assert ai.elo["large"] == 700


def test_a_candidate_outside_the_range_on_one_bucket_is_left_out() -> None:
    best, weak_large = candidate(500), candidate(300)
    ratings = {best.name: 900, weak_large.name: {"small": 700, "medium": 700, "large": 450}}

    table = select_levels([best, weak_large], fake_rate(ratings), CONFIG)

    assert weak_large.model not in [ai.model for ai in table.levels["hard"]]


def test_a_level_keeps_at_most_the_maximum_preferring_distant_candidates() -> None:
    best = candidate(900)
    medium = [candidate(i) for i in (300, 310, 320, 600)] + [candidate(305, run="run2")]
    ratings = {best.name: 900} | {c.name: 700 for c in medium}

    table = select_levels([best, *medium], fake_rate(ratings), CONFIG)

    chosen = {ai.model for ai in table.levels["hard"]}
    assert len(chosen) == 3
    # The other run and the far iteration are kept; close neighbors are not
    # all kept together.
    assert "run2_ckpt_00305.onnx" in chosen
    assert "run1_ckpt_00600.onnx" in chosen


def test_no_model_belongs_to_two_levels() -> None:
    """A candidate that fits two levels (with different settings) is used once."""
    best, flexible = candidate(900), candidate(500)
    ratings = {best.name: 900, flexible.name: 880}

    table = select_levels([best, flexible], fake_rate(ratings, loose_cost=180), CONFIG)

    models = [ai.model for level in LEVELS for ai in table.levels[level]]
    assert len(models) == len(set(models))


def test_the_table_file_lists_each_level_and_the_backup(tmp_path: Path) -> None:
    names = [candidate(i) for i in (50, 100, 300, 500, 700)]
    ratings = {
        names[0].name: 300, names[1].name: 500, names[2].name: 700,
        names[3].name: 900, names[4].name: 690,
    }
    table = select_levels(names, fake_rate(ratings), CONFIG)

    write_level_table(table, tmp_path / "levels.json")

    data = json.loads((tmp_path / "levels.json").read_text())
    assert set(data) == {"easy", "medium", "hard", "very_hard", "backup"}
    for level in LEVELS:
        for ai in data[level]:
            assert ai["model"].endswith(".onnx")
            assert set(ai["settings"]) == set(BUCKETS)
            for settings in ai["settings"].values():
                assert set(settings) == {"openingMoves", "openingTemperature", "band", "temperature"}
    assert data["backup"].endswith(".onnx")
    used = {ai["model"] for level in LEVELS for ai in data[level]}
    assert data["backup"] == "run1_ckpt_00700.onnx" or data["backup"] in used


def test_a_level_with_no_fitting_candidate_stays_empty() -> None:
    """Only Very Hard and Hard have candidates: production covers the others
    with the backup model."""
    best, hard = candidate(500), candidate(300)
    ratings = {best.name: 900, hard.name: 700}

    table = select_levels([best, hard], fake_rate(ratings), CONFIG)

    assert [ai.model for ai in table.levels["very_hard"]] == [best.model]
    assert [ai.model for ai in table.levels["hard"]] == [hard.model]
    assert table.levels["medium"] == [] and table.levels["easy"] == []


def test_very_hard_is_centered_on_the_best_candidate_and_listed_last() -> None:
    best = candidate(500)
    ratings = {best.name: {"small": 900, "medium": 1500, "large": 2100}}

    table = select_levels([best], fake_rate(ratings), CONFIG)

    (ai,) = table.levels["very_hard"]
    assert ai.elo == {"small": 900, "medium": 1500, "large": 2100}
    assert list(table.levels) == ["easy", "medium", "hard", "very_hard"]


RELATIVE = LevelConfig(gap=0.1, margin=0.03, max_ais=3, settings_grid=GRID, relative=True)


def test_relative_ranges_are_fractions_of_each_buckets_best_rating() -> None:
    ranges = level_ranges({"small": 1000.0, "large": 4000.0}, RELATIVE)

    assert ranges["very_hard"]["small"] == pytest.approx((970, 1030))
    assert ranges["hard"]["small"] == pytest.approx((870, 930))
    assert ranges["easy"]["small"] == pytest.approx((670, 730))
    assert ranges["hard"]["large"] == pytest.approx((3480, 3720))


def test_a_relative_margin_of_half_the_gap_is_refused() -> None:
    with pytest.raises(ValueError):
        level_ranges({"small": 900.0}, LevelConfig(gap=0.1, margin=0.05, relative=True))


def test_buckets_that_stretch_differently_still_give_every_level_an_ai() -> None:
    """Elo grows 4 times faster on large boards: no candidate is 200 Elo
    below the best on both, but each is 10% below on both."""
    scale = {"small": 1.0, "medium": 2.0, "large": 4.0}
    strengths = {"very_hard": 1000, "hard": 900, "medium": 800, "easy": 700}
    cands = {level: candidate(100 * i) for i, level in enumerate(strengths)}
    ratings = {
        cands[level].name: {b: strength * scale[b] for b in BUCKETS}
        for level, strength in strengths.items()
    }

    table = select_levels(list(cands.values()), fake_rate(ratings), RELATIVE)

    for level in strengths:
        assert [ai.model for ai in table.levels[level]] == [cands[level].model], level

    absolute = select_levels(list(cands.values()), fake_rate(ratings), CONFIG)
    assert absolute.levels["hard"] == [] and absolute.levels["easy"] == []
