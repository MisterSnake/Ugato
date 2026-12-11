"""The encoder against the shared encoding fixtures (`ai-model-format`)."""

from typing import Any

import pytest
import torch

from tests.support import ENCODING, load_json_folder, parse_grid
from ugato_training.encoding import PLANES, encode, encode_games
from ugato_training.engine import Games

FIXTURES = load_json_folder(ENCODING)


def expected_tensor(expected: dict[str, Any]) -> torch.Tensor:
    planes, height, width = expected["shape"]
    tensor = torch.empty(planes, height, width)
    for index, plane in enumerate(expected["planes"]):
        if isinstance(plane, list):
            tensor[index] = torch.tensor([[float(c) for c in row] for row in plane])
        else:
            tensor[index] = plane
    return tensor


def encode_position(position: dict[str, Any]) -> torch.Tensor:
    order = position["turnOrder"]
    owner, disabled = parse_grid(position["board"], order)
    scores = torch.tensor([position["scores"][name] for name in order])
    present = torch.tensor([name not in position["leftPlayers"] for name in order])
    return encode(
        owner=owner.unsqueeze(0),
        disabled=disabled.unsqueeze(0),
        on_board=torch.ones_like(disabled).unsqueeze(0),
        scores=scores.unsqueeze(0),
        mover=torch.tensor([order.index(position["mover"])]),
        present=present.unsqueeze(0),
    )[0]


def test_the_fixtures_cover_the_contract_scenarios() -> None:
    names = {fixture["name"] for fixture in FIXTURES}

    assert {
        "cell_planes",
        "constant_planes",
        "player_left",
        "other_mover_first",
        "other_mover_second",
        "three_players_rotated",
    } <= names


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda fixture: fixture["name"])
def test_encoding_fixture(fixture: dict[str, Any]) -> None:
    encoded = encode_position(fixture["position"])

    assert encoded.dtype == torch.float32
    expected = expected_tensor(fixture["expected"])
    assert encoded.shape == expected.shape
    for plane in range(len(PLANES)):
        assert torch.allclose(encoded[plane], expected[plane], atol=1e-6), PLANES[plane]


def test_there_are_24_named_planes() -> None:
    assert len(PLANES) == 24
    assert PLANES[0] == "live_0" and PLANES[-1] == "fill_ratio"


def test_padding_is_zero_except_where_the_board_is() -> None:
    games = Games.new([(8, 8), (10, 12)], num_players=2)
    games.mark(games.cell_index(0, 0))

    planes = encode_games(games)

    small = planes[0]
    assert small.shape == (24, 10, 12)
    assert small[:, 8:, :].abs().sum() == 0
    assert small[:, :, 8:].abs().sum() == 0
    assert torch.equal(small[12, :8, :8], torch.ones(8, 8))
    # The turn passed, so the cell marked by seat 0 is now the opponent's.
    assert small[1, 0, 0] == 1
    assert torch.allclose(small[23, :8, :8], torch.full((8, 8), 1 / 64))
