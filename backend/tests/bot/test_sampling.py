"""Move sampling: the shared band fixtures and the randomness of the AI's moves."""

import json
from pathlib import Path
from random import Random

import numpy as np
import pytest

from app.bot.sampling import SamplingSettings, band_moves, sample_move

SAMPLING = Path(__file__).parents[1] / "fixtures" / "sampling"


def sampling_cases() -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(SAMPLING.glob("*.json"))]


@pytest.mark.parametrize("case", sampling_cases(), ids=lambda case: case["name"])
def test_band_keeps_the_fixture_moves(case: dict) -> None:
    probabilities = np.array(case["probabilities"])
    legal = np.array(case.get("legal", [True] * len(probabilities)))

    kept = band_moves(probabilities, legal, case["band"])

    assert np.flatnonzero(kept).tolist() == case["kept"]


NEAR_TIE = np.array([0.3, 0.28, 0.25, 0.17])
ALL_LEGAL = np.ones(4, dtype=bool)
BAND = SamplingSettings(opening_moves=2, opening_temperature=1.0, band=0.8, temperature=1.0)


def moves(seed: int, opening: bool = False, count: int = 20) -> list[int]:
    rng = Random(seed)
    return [sample_move(NEAR_TIE, ALL_LEGAL, BAND, opening, rng) for _ in range(count)]


def test_different_seeds_give_different_moves_on_a_near_tie() -> None:
    assert moves(1) != moves(2)


def test_the_same_seed_reproduces_the_same_moves() -> None:
    assert moves(7) == moves(7)


def test_the_band_applies_only_after_the_opening() -> None:
    after = {move for seed in range(20) for move in moves(seed)}
    opening = {move for seed in range(20) for move in moves(seed, opening=True)}

    assert after == {0, 1, 2}, "the fourth move is outside the 80% band"
    assert 3 in opening, "the opening samples every legal move"


def test_a_forced_move_after_the_opening_is_played_for_every_seed() -> None:
    probabilities = np.array([0.02, 0.94, 0.03, 0.01])
    for seed in range(50):
        assert sample_move(probabilities, ALL_LEGAL, BAND, False, Random(seed)) == 1


def test_temperature_0_is_uniform_among_the_band() -> None:
    settings = SamplingSettings(band=0.8, temperature=0.0)
    seen = {sample_move(NEAR_TIE, ALL_LEGAL, settings, False, Random(seed)) for seed in range(40)}
    assert seen == {0, 1, 2}


def test_illegal_cells_are_never_played() -> None:
    probabilities = np.array([0.9, 0.05, 0.05, 0.0])
    legal = np.array([False, True, True, True])
    for seed in range(30):
        assert sample_move(probabilities, legal, BAND, True, Random(seed)) in {1, 2, 3}
        assert sample_move(probabilities, legal, BAND, False, Random(seed)) in {1, 2}
