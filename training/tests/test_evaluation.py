"""The evaluation of the network alone against fixed opponents."""

from pathlib import Path

import torch
import torch.nn.functional as F

from ugato_training import evaluation as evaluation_module
from ugato_training import search as search_module
from ugato_training import selfplay as selfplay_module
from ugato_training.elo import BUCKETS
from ugato_training.encoding import EMPTY_PLANE
from ugato_training.engine import KERNELS
from ugato_training.evaluation import EvaluationConfig, evaluate, load_opponents, score_share
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings

SMALL = EvaluationConfig(
    games=4,
    small=((8, 8), (8, 10)),
    medium=((8, 9),),
    large=((9, 9), (9, 10)),
)


def network(seed: int = 0) -> Network:
    torch.manual_seed(seed)
    return Network(NetworkConfig(blocks=1, channels=8, head_hidden=8)).eval()


def save_checkpoint(path: Path, net: Network) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"network_config": net.config, "network": net.state_dict()}, path)
    return path


class CompletingNetwork:
    """A fake network, the same under every symmetry, that beats a random
    player: it marks a cell that completes one of its Us when there is one,
    else a cell next to its own live cells."""

    def evaluate(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        batch, _, height, width = planes.shape
        own = planes[:, 0:1]
        empty = planes[:, EMPTY_PLANE]
        completing = torch.zeros_like(empty)
        for kernel in KERNELS:
            kernel = kernel.view(1, 1, 3, 3)
            counts = F.conv2d(F.pad(own, (0, 2, 0, 2)), kernel)  # by top-left corner
            missing_one = (counts == 4).float()
            cells = F.conv_transpose2d(missing_one, kernel)[:, 0, :height, :width]
            completing += (cells > 0).float() * empty
        near = F.conv2d(own, torch.ones(1, 1, 3, 3), padding=1)[:, 0]
        logits = 20 * completing + near
        value = torch.full((batch, 6), 1 / 6)
        return logits.flatten(1), value

    def eval(self) -> "CompletingNetwork":
        return self


def test_defaults() -> None:
    config = EvaluationConfig()

    assert config.every == 10 and config.games == 100 and config.checkpoints == ()
    assert config.sampling == SamplingSettings(opening_moves=3, opening_temperature=1.0)
    for bucket, (low, high) in BUCKETS.items():
        sizes = getattr(config, bucket)
        assert all(h <= w for h, w in sizes)
        assert all(low <= w <= high for _, w in sizes), bucket
        assert any(h == w for h, w in sizes) and any(h < w for h, w in sizes), bucket


def test_every_opponent_and_bucket_gets_the_points_of_its_games() -> None:
    result = evaluate(network(), SMALL, {}, seed=3)

    assert set(result) == {"random"}
    assert set(result["random"]) == set(BUCKETS)
    for bucket, entry in result["random"].items():
        assert set(entry) == {"games", "points", "wins", "draws", "losses", "score_share"}
        assert entry["games"] == 4
        assert entry["wins"] + entry["draws"] + entry["losses"] == 4
        assert entry["points"] == entry["wins"] + entry["draws"] / 2
        assert 0 <= entry["score_share"] <= 1


def test_a_network_that_completes_us_beats_the_random_player() -> None:
    config = EvaluationConfig(games=20, small=((8, 8), (8, 12)), medium=((13, 16),), large=((21, 24),))

    result = evaluate(CompletingNetwork(), config, {}, seed=0)

    for bucket, entry in result["random"].items():
        # The random player completes Us too as the board fills up, so the
        # share of points is far from 1 even when most games are won.
        assert entry["score_share"] > 0.52, bucket
        assert entry["points"] > 0.75 * entry["games"], bucket


def test_rectangles_are_played_with_sides_balanced(monkeypatch) -> None:
    played = []
    real = evaluation_module.play_out

    def recording(player, opponent, schedule):
        played.extend(schedule)
        return real(player, opponent, schedule)

    monkeypatch.setattr(evaluation_module, "play_out", recording)

    evaluate(network(), SMALL, {}, seed=0)

    assert ((8, 10), True) in played and ((8, 10), False) in played
    assert ((9, 10), True) in played and ((9, 10), False) in played
    assert sum(first for _, first in played) == len(played) / 2


def test_checkpoints_are_opponents_named_by_their_file_stem(tmp_path: Path) -> None:
    paths = [
        save_checkpoint(tmp_path / "ckpt_00010.pt", network(1)),
        save_checkpoint(tmp_path / "ckpt_00146.pt", network(2)),
    ]
    config = EvaluationConfig(
        games=2, small=((8, 8),), medium=((8, 8),), large=((8, 8),),
        checkpoints=tuple(str(path) for path in paths),
    )

    opponents = load_opponents(config)
    result = evaluate(network(), config, opponents, seed=0)

    assert set(opponents) == {"ckpt_00010", "ckpt_00146"}
    assert set(result) == {"random", "ckpt_00010", "ckpt_00146"}
    loaded = opponents["ckpt_00146"].state_dict()
    for name, weights in network(2).state_dict().items():
        assert torch.equal(loaded[name], weights)


def test_the_same_seed_gives_the_same_result_and_leaves_training_randomness_alone() -> None:
    net = network()
    before = torch.get_rng_state()

    assert evaluate(net, SMALL, {}, seed=3) == evaluate(net, SMALL, {}, seed=3)
    assert torch.equal(torch.get_rng_state(), before)


def test_the_network_never_searches(monkeypatch) -> None:
    def no_search(*args, **kwargs):
        raise AssertionError("the evaluation must not search")

    monkeypatch.setattr(search_module, "gumbel_search", no_search)
    monkeypatch.setattr(selfplay_module, "gumbel_search", no_search)

    evaluate(network(), SMALL, {"other": network(1)}, seed=0)


def test_points_share() -> None:
    assert score_share([30, 10], [10, 0]) == 0.8
    assert score_share([0], [0]) == 0.5, "no points on either side counts as even"
