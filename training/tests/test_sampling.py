"""The near-best band against the shared sampling fixtures."""

from typing import Any

import pytest
import torch

from tests.support import SAMPLING, load_json_folder
from ugato_training.sampling import band_moves

FIXTURES = load_json_folder(SAMPLING)


def test_the_fixtures_include_the_forced_move() -> None:
    assert "forced_move" in {fixture["name"] for fixture in FIXTURES}


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda fixture: fixture["name"])
def test_sampling_fixture(fixture: dict[str, Any]) -> None:
    probabilities = torch.tensor(fixture["probabilities"])
    legal = torch.tensor(fixture.get("legal", [True] * len(probabilities)))

    kept = band_moves(probabilities, legal, fixture["band"])

    assert kept.nonzero().flatten().tolist() == fixture["kept"]


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda fixture: fixture["name"])
def test_renormalizing_keeps_the_same_moves(fixture: dict[str, Any]) -> None:
    probabilities = torch.tensor(fixture["probabilities"])
    legal = torch.tensor(fixture.get("legal", [True] * len(probabilities)))
    renormalized = torch.where(legal, probabilities, 0.0)
    renormalized = renormalized / renormalized.sum()

    kept = band_moves(renormalized, legal, fixture["band"])

    assert kept.nonzero().flatten().tolist() == fixture["kept"]
