"""The replay buffer keeps examples compact and augments them when sampled."""

import pytest
import torch

from ugato_training.buffer import ReplayBuffer, StoredExample
from ugato_training.network import Network, NetworkConfig
from ugato_training.search import SearchConfig
from ugato_training.selfplay import Example, SelfPlayConfig, play_games
from ugato_training.symmetry import symmetries, transform_planes, transform_policy


@pytest.fixture(scope="module")
def examples() -> list[Example]:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2))
    games = play_games(network.evaluate, [(8, 8), (8, 10)], config, torch.Generator().manual_seed(0))
    return [example for game in games for example in game]


def test_packing_keeps_every_example_intact(examples: list[Example]) -> None:
    for example in examples:
        back = StoredExample.pack(example).unpack()

        assert torch.equal(back.planes, example.planes)
        assert back.planes.dtype == torch.float32
        assert torch.allclose(back.policy, example.policy, atol=1e-3)
        assert back.policy.dtype == torch.float32
        assert torch.equal(back.value, example.value)
        assert torch.equal(back.margin, example.margin)
        assert (back.has_policy, back.mover, back.final_scores) == (
            example.has_policy,
            example.mover,
            example.final_scores,
        )


def test_cell_planes_must_be_0_or_1(examples: list[Example]) -> None:
    broken = examples[0]
    planes = broken.planes.clone()
    planes[3, 0, 0] = 0.5

    with pytest.raises(ValueError):
        StoredExample.pack(Example(planes, *[getattr(broken, f) for f in
            ("policy", "has_policy", "value", "margin", "mover", "final_scores")]))


def test_a_30x30_example_takes_a_few_kilobytes() -> None:
    planes = torch.zeros(24, 30, 30)
    planes[10:13] = 1
    example = Example(
        planes=planes,
        policy=torch.full((900,), 1 / 900),
        has_policy=True,
        value=torch.tensor([1.0, 0, 0, 0, 0, 0]),
        margin=torch.zeros(5),
        mover=0,
        final_scores=(0, 0),
    )

    stored = StoredExample.pack(example)

    assert planes.nbytes + example.policy.nbytes > 88_000
    assert stored.nbytes() < 4_000


def test_samples_come_out_in_random_symmetries(examples: list[Example]) -> None:
    example = next(e for e in examples[5:] if e.has_policy)
    buffer = ReplayBuffer(capacity=10)
    buffer.add(example)
    copies = {
        tuple(transform_planes(example.planes, s).flatten().tolist()): transform_policy(
            example.policy, s, 8, 8
        )
        for s in symmetries(8, 8)
    }

    seen = set()
    for sample in buffer.sample(64, torch.Generator().manual_seed(0)):
        key = tuple(sample.planes.flatten().tolist())
        assert key in copies, "every sample is a symmetry of the stored example"
        assert torch.allclose(sample.policy, copies[key], atol=1e-3)
        seen.add(key)

    assert len(seen) > 1


def test_the_oldest_examples_make_room_for_new_ones(examples: list[Example]) -> None:
    buffer = ReplayBuffer(capacity=3)
    for example in examples[:5]:
        buffer.add(example)

    assert len(buffer) == 3
    assert torch.equal(list(buffer)[0].unpack().planes, examples[2].planes)


def test_rectangular_boards_come_out_in_their_4_symmetries(examples: list[Example]) -> None:
    example = next(e for e in examples if e.planes.shape[1:] == (8, 10) and e.has_policy)
    buffer = ReplayBuffer(capacity=1)
    buffer.add(example)

    shapes = set()
    seen = set()
    for sample in buffer.sample(64, torch.Generator().manual_seed(0)):
        shapes.add(tuple(sample.planes.shape))
        seen.add(tuple(sample.planes.flatten().tolist()))

    assert shapes == {(24, 8, 10)}
    assert len(seen) <= 4
