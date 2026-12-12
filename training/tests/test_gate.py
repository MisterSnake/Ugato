"""The promotion gate and its evaluation match."""

from collections import Counter

import pytest
import torch

from ugato_training.elo import BUCKETS
from ugato_training.engine import Games
from ugato_training.gate import Gate, GateConfig, match_schedule, play_match, play_out
from ugato_training.ladder import ModelPlayer
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings

SIZES = [(8, 8), (10, 12)]


class Recorder:
    """A fake player: marks the first empty cell, chooses the first U, and
    records the board size and seat of every move it makes."""

    def __init__(self) -> None:
        self.moves: list[tuple[tuple[int, int], int]] = []

    def __call__(self, games: Games) -> torch.Tensor:
        actions = torch.zeros(games.batch_size, dtype=torch.int64)
        legal = games.legal_marks()
        for index in range(games.batch_size):
            self.moves.append((games.board_size(index), int(games.current[index])))
            if not games.choosing[index]:
                actions[index] = int(legal[index].nonzero()[0])
        return actions


def known_strength(win_rate: float):
    """A fake match: the candidate wins `win_rate` of the games, loses the rest."""

    def match(candidate, best, schedule) -> list[float]:
        wins = round(win_rate * len(schedule))
        return [1.0] * wins + [0.0] * (len(schedule) - wins)

    return match


def test_the_schedule_balances_sides_and_sizes() -> None:
    schedule = match_schedule(SIZES, games=8)

    assert Counter(size for size, _ in schedule) == {(8, 8): 4, (10, 12): 4}
    assert Counter(schedule) == {
        ((8, 8), True): 2,
        ((8, 8), False): 2,
        ((10, 12), True): 2,
        ((10, 12), False): 2,
    }


def test_the_match_plays_each_side_and_size_as_scheduled() -> None:
    candidate, best = Recorder(), Recorder()
    schedule = match_schedule(SIZES, games=4)

    results = play_match(candidate, best, schedule)

    assert len(results) == 4
    assert set(results) <= {0.0, 0.5, 1.0}
    # The candidate moved as seat 0 when it went first, as seat 1 otherwise.
    assert {(size, seat) for size, seat in candidate.moves} == {
        ((8, 8), 0), ((8, 8), 1), ((10, 12), 0), ((10, 12), 1)
    }
    assert Counter(seat for _, seat in candidate.moves) == Counter(
        seat for _, seat in best.moves
    )


def test_identical_players_share_the_points() -> None:
    """With the same deterministic player on both sides, each pairing is
    played once from each side, so the candidate scores exactly half."""
    schedule = match_schedule(SIZES, games=4)

    results = play_match(Recorder(), Recorder(), schedule)

    assert sum(results) == pytest.approx(len(results) / 2)


@pytest.mark.parametrize(("win_rate", "promoted"), [(0.58, True), (0.52, False), (0.56, True)])
def test_the_gate_promotes_above_55_percent(win_rate: float, promoted: bool) -> None:
    gate = Gate(GateConfig(games=50, sizes=tuple(SIZES)), match=known_strength(win_rate))

    decision = gate.decide(Recorder(), Recorder())

    assert decision.promoted is promoted
    assert decision.score == pytest.approx(win_rate)


def test_exactly_55_percent_is_not_enough() -> None:
    gate = Gate(GateConfig(games=20, sizes=tuple(SIZES)), match=known_strength(0.55))

    assert gate.decide(Recorder(), Recorder()).promoted is False


def test_the_gate_plays_about_200_games_with_opening_sampling_by_default() -> None:
    config = GateConfig()

    assert config.games == 200
    assert config.sampling == SamplingSettings(opening_moves=3, opening_temperature=1.0)


def test_networks_alone_with_the_gate_sampling_play_mostly_distinct_games() -> None:
    """Two deterministic networks would replay the same game for each size and
    side; the opening sampling and random symmetries make the games differ."""
    torch.manual_seed(0)
    first = Network(NetworkConfig(blocks=1, channels=8, head_hidden=8)).eval()
    second = Network(NetworkConfig(blocks=1, channels=8, head_hidden=8)).eval()
    generator = torch.Generator().manual_seed(0)
    settings = dict.fromkeys(BUCKETS, GateConfig().sampling)
    schedule = match_schedule([(8, 8)], 40)

    games, _ = play_out(
        ModelPlayer(first.evaluate, settings, generator),
        ModelPlayer(second.evaluate, settings, generator),
        schedule,
    )

    distinct = {tuple(games.owner[i].flatten().tolist()) for i in range(games.batch_size)}
    assert len(distinct) >= 36
