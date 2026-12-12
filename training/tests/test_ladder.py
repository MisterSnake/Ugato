"""Ladder players pick moves with production's sampling, and the runner rates them."""

from typing import Any

import pytest
import torch
import torch.nn.functional as F

from tests.support import SAMPLING, load_json_folder, parse_grid
from ugato_training.elo import ANCHOR
from ugato_training.engine import Games
from ugato_training.ladder import LadderConfig, ModelPlayer, RandomPlayer, run_ladder
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings, sample_move

FIXTURES = load_json_folder(SAMPLING)
SEEDS = range(200)


def picks(fixture: dict[str, Any], settings: SamplingSettings, opening: bool) -> set[int]:
    probabilities = torch.tensor(fixture["probabilities"])
    legal = torch.tensor(fixture.get("legal", [True] * len(probabilities)))
    return {
        sample_move(probabilities, legal, settings, opening, torch.Generator().manual_seed(s))
        for s in SEEDS
    }


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda fixture: fixture["name"])
@pytest.mark.parametrize("temperature", [0.0, 1.0])
def test_after_the_opening_moves_come_from_the_band(fixture: dict, temperature: float) -> None:
    settings = SamplingSettings(band=fixture["band"], temperature=temperature)

    chosen = picks(fixture, settings, opening=False)

    assert chosen <= set(fixture["kept"])
    if temperature == 0:
        # Uniform among the kept moves: with 200 seeds every one shows up.
        assert chosen == set(fixture["kept"])


def test_a_forced_move_is_played_for_every_seed() -> None:
    forced = next(f for f in FIXTURES if f["name"] == "forced_move")

    assert picks(forced, SamplingSettings(band=0.8, temperature=1.0), opening=False) == {0}


def test_the_opening_samples_outside_the_band() -> None:
    near_tie = next(f for f in FIXTURES if f["name"] == "near_tie")
    settings = SamplingSettings(opening_moves=4, opening_temperature=1.0, band=0.8)

    assert 3 in picks(near_tie, settings, opening=True)
    assert 3 not in picks(near_tie, settings, opening=False)


class NeighborNetwork:
    """A fake network, the same under every symmetry: each cell scores the
    mover's live cells around it (2 per side neighbor, 1 per corner). It
    records the boards it is given."""

    def __init__(self) -> None:
        self.seen: set[tuple] = set()

    def __call__(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        for board in planes:
            self.seen.add(tuple(board[0].flatten().tolist()))
        kernel = torch.tensor([[1.0, 2, 1], [2, 0, 2], [1, 2, 1]]).view(1, 1, 3, 3)
        logits = 3 * F.conv2d(planes[:, 0:1], kernel, padding=1).flatten(1)
        value = torch.zeros(planes.shape[0], 6)
        value[:, 5] = 1
        return logits, value


def test_a_random_symmetry_is_mapped_back_onto_the_real_board() -> None:
    # The mover owns (0, 0) and (0, 2): (0, 1) scores 4, every other cell less.
    owner, disabled = parse_grid(["R.R", "...", "B.B"], ["R", "B"])
    network = NeighborNetwork()
    chosen = set()
    for seed in range(40):
        games = Games.from_position(owner, disabled, torch.tensor([0, 0]), current=0)
        settings = {"small": SamplingSettings(band=1.0)}
        player = ModelPlayer(network, settings, torch.Generator().manual_seed(seed))
        chosen.add(int(player(games)[0]))

    assert chosen == {1}
    assert len(network.seen) > 1, "the board was shown in more than one orientation"


def test_each_bucket_uses_its_own_settings() -> None:
    """Small boards keep only the best move, large boards every move."""
    network = NeighborNetwork()
    settings = {
        "small": SamplingSettings(band=1.0),
        "large": SamplingSettings(band=0.0),
    }
    for size, expected_many in (((8, 8), False), ((21, 21), True)):
        chosen = set()
        for seed in range(30):
            games = Games.new([size], num_players=2)
            games.owner[0, 0, 0] = 0  # the mover owns a corner
            player = ModelPlayer(network, settings, torch.Generator().manual_seed(seed))
            chosen.add(int(player(games)[0]))
        assert (len(chosen) > 3) is expected_many, size


class CountingNetwork(NeighborNetwork):
    """`NeighborNetwork`, counting its calls, with a value that depends on the
    position so that choices between candidates differ."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def __call__(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        self.calls += 1
        logits, _ = super().__call__(planes)
        value = torch.softmax(planes[:, :6].flatten(2).sum(dim=2) / 10, dim=1)
        return logits, value


def mixed_batch() -> Games:
    """Games of three sizes, mid-game, two of them in a choose phase."""
    generator = torch.Generator().manual_seed(7)
    random_player = RandomPlayer(generator)
    parts = []
    for size in [(8, 8), (10, 12), (8, 8), (13, 13), (10, 12)]:
        game = Games.new([size], num_players=2)
        for _ in range(int(torch.randint(5, 30, (1,), generator=generator))):
            move = random_player(game)
            if game.choosing[0]:
                game.choose(move)
            else:
                game.mark(move)
        parts.append(game)
    for scores in ([0, 0], [2, 3]):
        # Marking (1, 2) completes two Us at once: a choose phase.
        rows = ["R.R.R...", "RR.RR...", "....B...", ".B..B...", "B.......", "......B.", "........", "........"]
        owner, disabled = parse_grid(rows, ["R", "B"])
        game = Games.from_position(owner, disabled, torch.tensor(scores), current=0)
        game.mark(game.cell_index(1, 2))
        parts.insert(1 + len(parts) // 2, game)
    return Games.cat(parts)


def test_a_batch_gives_the_moves_of_each_game_played_alone() -> None:
    games = mixed_batch()
    assert games.choosing.any() and (~games.choosing).sum() >= 3
    settings = {
        "small": SamplingSettings(opening_moves=40, opening_temperature=1.0),
        "medium": SamplingSettings(band=0.5, temperature=1.0),
    }

    batched = ModelPlayer(CountingNetwork(), settings, torch.Generator().manual_seed(3))(games)
    alone_player = ModelPlayer(CountingNetwork(), settings, torch.Generator().manual_seed(3))
    alone = []
    for index in range(games.batch_size):
        game = games.select(index)
        move = int(alone_player(game)[0])
        if not game.choosing[0]:
            move = games.cell_index(*divmod(move, game.width))
        alone.append(move)

    assert batched.tolist() == alone


def test_marks_of_a_batch_are_evaluated_once_per_board_size() -> None:
    games = Games.new([(8, 8), (10, 12), (8, 8), (10, 12), (8, 8)], num_players=2)
    network = CountingNetwork()

    ModelPlayer(network, {"small": SamplingSettings()}, torch.Generator().manual_seed(0))(games)

    assert network.calls == 2


def test_the_random_player_picks_legal_moves_uniformly() -> None:
    games = Games.new([(8, 8)], num_players=2)
    player = RandomPlayer(torch.Generator().manual_seed(0))

    chosen = {int(player(games)[0]) for _ in range(300)}

    assert len(chosen) > 50


def test_a_small_ladder_rates_every_player_in_every_bucket() -> None:
    torch.manual_seed(0)
    networks = [Network(NetworkConfig(blocks=1, channels=8, head_hidden=8)).eval() for _ in range(2)]
    settings = {bucket: SamplingSettings(band=0.9) for bucket in ("small", "medium", "large")}
    generator = torch.Generator().manual_seed(0)
    players = {
        ANCHOR: RandomPlayer(generator),
        "ckpt_1": ModelPlayer(networks[0].evaluate, settings, generator),
        "ckpt_2": ModelPlayer(networks[1].evaluate, settings, generator),
    }
    config = LadderConfig(
        games_per_pair=2,
        bucket_sizes={"small": ((8, 8),), "medium": ((13, 13),), "large": ((21, 21),)},
    )

    report = run_ladder(players, config)

    assert set(report["ratings"]) == {"small", "medium", "large"}
    for bucket, rated in report["ratings"].items():
        assert set(rated) == set(players), bucket
        assert rated[ANCHOR] == 0
    assert report["games"] == 3 * 3 * 2  # pairs x buckets x games per pair
