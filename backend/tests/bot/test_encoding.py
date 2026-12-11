"""The encoder, the policy indexes and the symmetries, against the shared fixtures."""

import json
from pathlib import Path

import numpy as np
import pytest

from app.bot.encoding import PLANES, encode
from app.bot.symmetry import (
    cell_index,
    index_cell,
    policy_back,
    symmetries,
    transform_planes,
)
from tests.games.boards import parse_board

FIXTURES = Path(__file__).parents[1] / "fixtures"
ENCODING = FIXTURES / "encoding"
TRAINING_FIXTURES = Path(__file__).parents[3] / "training" / "tests" / "fixtures"


def encoding_cases() -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(ENCODING.glob("*.json"))]


def expected_planes(expected: dict) -> np.ndarray:
    _, height, width = expected["shape"]
    planes = []
    for plane in expected["planes"]:
        if isinstance(plane, str | list) and not isinstance(plane, int | float):
            planes.append([[float(char) for char in row] for row in plane])
        else:
            planes.append(np.full((height, width), float(plane)))
    return np.array(planes, dtype=np.float64)


@pytest.mark.parametrize("case", encoding_cases(), ids=lambda case: case["name"])
def test_encoder_matches_every_shared_fixture(case: dict) -> None:
    position = case["position"]
    planes = encode(
        parse_board("/".join(position["board"])),
        position["turnOrder"],
        position["mover"],
        position["scores"],
        set(position["leftPlayers"]),
    )

    assert list(planes.shape) == case["expected"]["shape"]
    assert planes.dtype == np.float32
    np.testing.assert_allclose(planes, expected_planes(case["expected"]), atol=1e-6)


def test_every_encoding_fixture_runs() -> None:
    assert len(encoding_cases()) >= 6
    assert len(PLANES) == 24


def folder_bytes(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


@pytest.mark.parametrize("name", ["encoding", "sampling"])
def test_fixture_copies_match_the_training_copies(name: str) -> None:
    if not TRAINING_FIXTURES.is_dir():
        pytest.skip("training/ is not in this checkout")
    assert folder_bytes(FIXTURES / name) == folder_bytes(TRAINING_FIXTURES / name)


def test_policy_index_and_cell_both_ways() -> None:
    # A 10 x 8 board (width 10): cell (2, 3) is index 23.
    assert cell_index(2, 3, width=10) == 23
    assert index_cell(23, width=10) == (2, 3)


def test_square_boards_have_8_symmetries_and_others_4() -> None:
    assert len(symmetries(8, 8)) == 8
    assert len(symmetries(8, 10)) == 4


@pytest.mark.parametrize("height, width", [(3, 3), (3, 4)])
def test_each_symmetry_moves_a_cell_and_its_policy_back(height: int, width: int) -> None:
    grid = np.arange(height * width, dtype=np.float32).reshape(height, width)
    for symmetry in symmetries(height, width):
        moved = transform_planes(grid, symmetry)
        assert sorted(moved.reshape(-1)) == sorted(grid.reshape(-1))
        back = transform_planes(moved, symmetry, inverse=True)
        np.testing.assert_array_equal(back, grid)
        # A policy that scores each transformed cell by its original index
        # comes back as the identity.
        np.testing.assert_array_equal(
            policy_back(moved.reshape(-1), symmetry, height, width), grid.reshape(-1)
        )
