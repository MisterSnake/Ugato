"""The network's input and output shapes (`ai-model-format`)."""

import pytest
import torch

from ugato_training.encoding import encode_games
from ugato_training.engine import Games
from ugato_training.network import Network, NetworkConfig

# (height, width): 8x8, 30x12 (width 30, height 12) and 30x30.
SIZES = [(8, 8), (12, 30), (30, 30)]


@pytest.fixture(scope="module")
def network() -> Network:
    torch.manual_seed(0)
    return Network(NetworkConfig()).eval()


def test_starting_size_is_6_blocks_of_32_channels(network: Network) -> None:
    assert network.config == NetworkConfig(blocks=6, channels=32)
    assert 100_000 < network.parameter_count() < 130_000


@pytest.mark.parametrize(("height", "width"), SIZES)
def test_output_shapes(network: Network, height: int, width: int) -> None:
    board = torch.rand(3, 24, height, width)
    board[:, 12] = 1

    with torch.no_grad():
        out = network(board)

    assert out.policy_logits.shape == (3, height * width)
    assert out.value.shape == (3, 6)
    assert torch.allclose(out.value.sum(dim=1), torch.ones(3), atol=1e-5)
    assert ((out.value >= 0) & (out.value <= 1)).all()
    assert out.score_margin.shape == (3, 5)


def test_a_padded_game_gives_the_same_outputs_as_alone(network: Network) -> None:
    padded = encode_games(Games.new([(8, 8), (10, 12)], num_players=2))
    alone = encode_games(Games.new([(8, 8)], num_players=2))

    with torch.no_grad():
        out_padded = network(padded)
        out_alone = network(alone)

    policy = out_padded.policy_logits[0].view(10, 12)[:8, :8].flatten()
    assert torch.allclose(policy, out_alone.policy_logits[0], atol=1e-5)
    assert torch.allclose(out_padded.value[0], out_alone.value[0], atol=1e-5)
    assert torch.allclose(out_padded.score_margin[0], out_alone.score_margin[0], atol=1e-5)
