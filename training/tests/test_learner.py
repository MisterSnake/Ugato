"""The training step."""

import time

import torch

from ugato_training.learner import TrainConfig, collate, losses, make_optimizer, train_step
from ugato_training.network import Network, NetworkConfig
from ugato_training.search import SearchConfig
from ugato_training.selfplay import SelfPlayConfig, play_games


def examples() -> list:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2))
    games = play_games(network.evaluate, [(8, 8), (8, 10)], config, torch.Generator().manual_seed(0))
    return [example for game in games for example in game]


def test_collate_pads_mixed_sizes() -> None:
    batch = collate(examples())

    assert batch.planes.shape[1:] == (24, 8, 10)
    assert batch.policy.shape[1] == 80
    assert batch.value.shape[1] == 6
    assert batch.margin.shape[1] == 5
    # A policy of an 8x8 example keeps its cells where the padded board has them.
    first = examples()[0]
    padded = batch.policy[0].view(8, 10)
    assert torch.equal(padded[:, :8].reshape(-1), first.policy)
    assert (padded[:, 8:] == 0).all()


def test_a_few_steps_lower_every_loss() -> None:
    torch.manual_seed(1)
    started = time.monotonic()
    data = collate(examples())
    # A random network's search gives nearly uniform targets, already at the
    # loss's floor: train towards one empty cell per position instead.
    empty = data.planes[:, 10].flatten(1) > 0
    first_empty = empty.float().argmax(dim=1)
    data.policy = torch.nn.functional.one_hot(first_empty, data.policy.shape[1]).float()
    data.policy[~empty.any(dim=1)] = 0
    network = Network(NetworkConfig(blocks=2, channels=16))
    config = TrainConfig(learning_rate=1e-2)
    optimizer = make_optimizer(network, config)

    network.eval()
    with torch.no_grad():
        before = losses(network, data, config)
    for _ in range(30):
        train_step(network, optimizer, data, config)
    network.eval()
    with torch.no_grad():
        after = losses(network, data, config)

    for name in ("policy", "value", "margin", "total"):
        assert after[name] < before[name], name
    assert time.monotonic() - started < 60


def test_the_margin_loss_is_weighted_a_tenth() -> None:
    assert TrainConfig().margin_weight == 0.1


def test_the_margin_loss_weighs_about_as_much_as_the_value_loss() -> None:
    """On self-play examples of a small random network, the margin loss must
    not vanish next to the value loss (normalized by area it was about 0.002
    of it, so the margin head learned almost nothing). Across seeds the ratio
    is about 0.06 to 0.2, so the bound sits well above 0.002, not at 0.1."""
    torch.manual_seed(2)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2), opening_moves=8)
    sizes = [(8, 8), (8, 10), (10, 10), (10, 12)] * 2
    games = play_games(network.evaluate, sizes, config, torch.Generator().manual_seed(2))
    data = collate([example for game in games for example in game])

    with torch.no_grad():
        result = losses(Network(NetworkConfig(blocks=1, channels=8)).eval(), data, TrainConfig())

    assert 0.03 < result["margin"] / result["value"] < 10


def test_a_position_with_no_empty_cell_gives_finite_gradients() -> None:
    """A choose phase after the last mark has no empty cell to mask with."""
    data = collate(examples())
    data.planes[0, 10] = 0
    data.has_policy[0] = False
    network = Network(NetworkConfig(blocks=1, channels=8))
    config = TrainConfig()

    train_step(network, make_optimizer(network, config), data, config)

    assert all(torch.isfinite(p).all() for p in network.parameters())
