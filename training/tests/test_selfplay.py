"""Self-play games and their training examples."""

import dataclasses

import pytest
import torch

from ugato_training import selfplay as selfplay_module

from ugato_training.encoding import EMPTY_PLANE, encode_games
from ugato_training.engine import Games
from ugato_training.gate import Player
from ugato_training.ladder import RandomPlayer
from ugato_training.network import Network, NetworkConfig
from ugato_training.search import SearchConfig
from ugato_training.selfplay import DRAW, Example, PoolGame, SelfPlayConfig, play_games, pool_games
from ugato_training.symmetry import symmetries, transform_planes, transform_policy


@pytest.fixture(scope="module")
def game() -> list[Example]:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=4, considered=4), opening_moves=4)
    return play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(0))[0]


def test_one_example_per_move(game: list[Example]) -> None:
    marks = [example for example in game if example.has_policy]
    choices = [example for example in game if not example.has_policy]

    # The game ends when the board is full: every cell was marked once.
    assert len(marks) == 64
    assert len(game) == len(marks) + len(choices)


def test_examples_hold_the_encoded_position(game: list[Example]) -> None:
    empty = encode_games(Games.new([(8, 8)], num_players=2))[0]

    assert torch.equal(game[0].planes, empty)
    assert all(example.planes.shape == (24, 8, 8) for example in game)
    # Each mark fills one more cell.
    filled = [64 - int(example.planes[EMPTY_PLANE].sum()) for example in game if example.has_policy]
    assert filled == list(range(64))


def test_policy_is_the_search_policy_over_empty_cells(game: list[Example]) -> None:
    for example in game:
        if example.has_policy:
            empty = example.planes[EMPTY_PLANE].flatten().bool()
            assert torch.isclose(example.policy.sum(), torch.tensor(1.0), atol=1e-5)
            assert (example.policy[~empty] == 0).all()
        else:
            assert (example.policy == 0).all()


def test_value_and_margin_targets_are_the_final_result(game: list[Example]) -> None:
    final = game[-1].final_scores
    assert all(example.final_scores == final for example in game)
    for example in game:
        mine, theirs = final[example.mover], final[1 - example.mover]
        expected = 0 if mine > theirs else 1 if mine < theirs else DRAW
        assert int(example.value.argmax()) == expected
        assert example.value.sum() == 1
        # The margin is the final point difference, in points.
        assert torch.equal(
            example.margin, torch.tensor([mine - theirs, theirs - mine, 0, 0, 0], dtype=torch.float32)
        )


def test_the_margin_target_is_the_point_difference_in_points() -> None:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=4, considered=4), opening_moves=4)
    games = play_games(network.evaluate, [(8, 8)] * 4, config, torch.Generator().manual_seed(0))

    decided = [game for game in games if len(set(game[-1].final_scores)) > 1]
    assert decided, "the seed must give at least one game that is not a draw"
    for game in decided:
        for example in game:
            final = example.final_scores
            mine, theirs = final[example.mover], final[1 - example.mover]
            assert example.margin.tolist() == [mine - theirs, theirs - mine, 0, 0, 0]


def test_same_seed_same_game() -> None:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2))

    first = play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(5))[0]
    second = play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(5))[0]

    assert [torch.equal(a.policy, b.policy) for a, b in zip(first, second)] == [True] * len(first)


class SeatRecorder:
    """A random player that records the seat it moves for in every game."""

    def __init__(self, generator: torch.Generator) -> None:
        self.random = RandomPlayer(generator)
        self.seats: list[int] = []

    def __call__(self, games: Games) -> torch.Tensor:
        self.seats += games.current.tolist()
        return self.random(games)


def pool_network() -> Network:
    torch.manual_seed(0)
    return Network(NetworkConfig(blocks=1, channels=8)).eval()


POOL_CONFIG = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2), pool_share=1.0, pool=("random",))


def test_pool_defaults() -> None:
    config = SelfPlayConfig()

    assert config.pool_share == 0.25
    assert config.pool == ("random", "checkpoint", "noisy")


def test_the_share_of_pool_games_and_balanced_sides() -> None:
    kinds = []

    def player(kind: str) -> Player:
        kinds.append(kind)
        return RandomPlayer(torch.Generator())

    opponents = pool_games(64, SelfPlayConfig(), torch.Generator().manual_seed(0), player)

    pool = [game for game in opponents if game is not None]
    assert len(opponents) == 64 and len(pool) == 16
    assert sum(game.seat == 0 for game in pool) == 8
    assert set(kinds) == {"random", "checkpoint", "noisy"}
    assert len(pool_games(2, SelfPlayConfig(), torch.Generator(), player)) == 2


def test_the_pool_kinds_are_picked_with_equal_weight() -> None:
    kinds = []

    def player(kind: str) -> Player:
        kinds.append(kind)
        return RandomPlayer(torch.Generator())

    pool_games(600, dataclasses.replace(SelfPlayConfig(), pool_share=1.0), torch.Generator().manual_seed(0), player)

    for kind in ("random", "checkpoint", "noisy"):
        assert 150 < kinds.count(kind) < 250, kind


def test_only_the_trained_network_moves_become_examples() -> None:
    generator = torch.Generator().manual_seed(1)
    opponent = SeatRecorder(generator)
    opponents = [PoolGame(opponent, seat=0), PoolGame(opponent, seat=1)]

    games = play_games(pool_network().evaluate, [(8, 8), (8, 8)], POOL_CONFIG, generator, opponents)

    for game, pool_game in zip(games, opponents):
        assert all(example.mover == pool_game.seat for example in game)
        marks = sum(example.has_policy for example in game)
        assert 20 < marks < 44, "about half of the 64 marks are the trained network's"
        final = game[-1].final_scores
        mine, theirs = final[pool_game.seat], final[1 - pool_game.seat]
        for example in game:
            expected = 0 if mine > theirs else 1 if mine < theirs else DRAW
            assert int(example.value.argmax()) == expected
            assert example.margin[0] == mine - theirs
    assert set(opponent.seats) == {0, 1}
    assert len(opponent.seats) > 40, "the opponent made the other moves"


def test_pool_games_are_the_same_with_the_same_seed() -> None:
    def play(seed: int) -> list[list[Example]]:
        generator = torch.Generator().manual_seed(seed)
        opponents = pool_games(4, POOL_CONFIG, generator, lambda kind: RandomPlayer(generator))
        return play_games(pool_network().evaluate, [(8, 8)] * 4, POOL_CONFIG, generator, opponents)

    first, second = play(5), play(5)

    assert [len(game) for game in first] == [len(game) for game in second]
    for one, two in zip(first, second):
        assert all(torch.equal(a.planes, b.planes) for a, b in zip(one, two))


def filled(example: Example) -> int:
    return int((example.planes[EMPTY_PLANE] == 0).sum())


def test_random_starts_are_off_by_default() -> None:
    config = SelfPlayConfig()

    assert config.random_start_share == 0.0 and config.random_start_fill == 0.2


def test_a_share_of_games_starts_from_random_marks_that_are_not_examples() -> None:
    config = SelfPlayConfig(
        search=SearchConfig(simulations=2, considered=2), random_start_share=0.5, random_start_fill=0.25
    )

    games = play_games(pool_network().evaluate, [(8, 8)] * 4, config, torch.Generator().manual_seed(0))

    assert [filled(game[0]) for game in games] == [16, 16, 0, 0]
    for game in games[:2]:
        assert sum(example.has_policy for example in game) == 64 - 16
        first = game[0].planes
        # Both players marked, in turn: seat 0 is to move again after 16 marks.
        assert int(first[0].sum() + first[5].sum()) == 8
        assert int(first[1].sum() + first[6].sum()) == 8


def test_random_start_marks_follow_the_rules_and_score_their_us() -> None:
    config = SelfPlayConfig(
        search=SearchConfig(simulations=2, considered=2), random_start_share=1.0, random_start_fill=0.7
    )

    games = play_games(pool_network().evaluate, [(8, 8)] * 4, config, torch.Generator().manual_seed(0))

    scored = 0
    for game in games:
        first = game[0].planes
        disabled = int(first[5:10].sum())
        scores = first[18:20, 0, 0] * 64 / 5  # planes 18-19 hold score * 5 / area
        assert disabled == 5 * round(float(scores.sum()))
        scored += disabled
    assert scored > 0, "random starts this full complete some Us"


def test_self_play_searches_with_its_own_reduced_final_noise(monkeypatch) -> None:
    from ugato_training import selfplay as selfplay_module

    seen = []
    real = selfplay_module.gumbel_search

    def recording(games, evaluator, config, generator):
        seen.append(config.final_noise)
        return real(games, evaluator, config, generator)

    monkeypatch.setattr(selfplay_module, "gumbel_search", recording)
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=2, considered=2))

    play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(0))

    assert SelfPlayConfig().final_noise == 0.0
    assert seen and set(seen) == {0.0}


def test_the_policy_target_is_the_move_the_search_chose_by_default() -> None:
    """Trained on the chosen move, a network alone beat its starting point 60%
    against 52% with the improved policy, on the same games (design, decision 4).
    Without noise or opening sampling, that is the move played."""
    assert SelfPlayConfig().policy_target == "chosen"
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(
        search=SearchConfig(simulations=4, considered=4), final_noise=0.0, opening_moves=0
    )
    (game,) = play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(0))

    marks = [example for example in game if example.has_policy]
    for example, after in zip(marks, marks[1:]):
        marked = (example.planes[EMPTY_PLANE] - after.planes[EMPTY_PLANE]).flatten()
        assert torch.equal(example.policy, marked), "one-hot on the cell marked"


def test_the_chosen_target_is_the_search_choice_not_the_sampled_opening_mark(monkeypatch) -> None:
    """Sampled opening marks vary the games; the target stays the move the
    search chose."""
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=4, considered=4), opening_moves=6)
    bests = []
    real = selfplay_module.gumbel_search

    def recording(games, evaluator, search, generator):
        result = real(games, evaluator, search, generator)
        if not bool(games.choosing[0]):
            bests.append(int(result.action[0]))
        return result

    monkeypatch.setattr(selfplay_module, "gumbel_search", recording)
    (game,) = play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(1))

    marks = [example for example in game if example.has_policy]
    assert [int(example.policy.argmax()) for example in marks] == bests
    played = [
        int((example.planes[EMPTY_PLANE] - after.planes[EMPTY_PLANE]).flatten().argmax())
        for example, after in zip(marks, marks[1:])
    ]
    assert played[:6] != bests[:6], "some sampled opening marks differ from the target"
    assert played[6:] == bests[6 : len(played)], "after the opening, the move played is the target"


def test_the_improved_policy_target_stays_available() -> None:
    torch.manual_seed(0)
    network = Network(NetworkConfig(blocks=1, channels=8)).eval()
    config = SelfPlayConfig(search=SearchConfig(simulations=4, considered=4), policy_target="improved")
    (game,) = play_games(network.evaluate, [(8, 8)], config, torch.Generator().manual_seed(0))

    assert any(int((example.policy > 0).sum()) > 1 for example in game if example.has_policy)
