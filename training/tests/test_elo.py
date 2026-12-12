"""Elo ratings from match results, per board-size bucket."""

import pytest

from ugato_training.elo import ANCHOR, GameResult, bucket_of, ratings, ratings_by_bucket


def results(a: str, b: str, wins: int, losses: int, draws: int = 0, size=(8, 8)) -> list:
    return (
        [GameResult(a, b, 1.0, size)] * wins
        + [GameResult(a, b, 0.0, size)] * losses
        + [GameResult(a, b, 0.5, size)] * draws
    )


def test_buckets_follow_the_larger_side() -> None:
    assert bucket_of(8, 8) == "small"
    assert bucket_of(10, 12) == "small"
    assert bucket_of(8, 13) == "medium"
    assert bucket_of(20, 20) == "medium"
    assert bucket_of(12, 21) == "large"
    assert bucket_of(30, 30) == "large"


def test_ratings_come_out_in_order_with_the_random_player_at_0() -> None:
    games = (
        results("strong", ANCHOR, 90, 10)
        + results("middle", ANCHOR, 70, 30)
        + results("strong", "middle", 70, 30)
    )

    rated = ratings(games)

    assert rated[ANCHOR] == 0
    assert rated["strong"] > rated["middle"] > 0


def test_a_75_percent_score_against_random_is_about_191_elo() -> None:
    rated = ratings(results("player", ANCHOR, 300, 100))

    assert rated["player"] == pytest.approx(191, abs=10)


def test_draws_count_as_half_points() -> None:
    rated = ratings(results("player", ANCHOR, 0, 0, draws=200) + results("other", ANCHOR, 100, 100))

    assert rated["player"] == pytest.approx(0, abs=5)
    assert rated["other"] == pytest.approx(0, abs=5)


def test_a_player_who_never_lost_still_gets_a_finite_rating() -> None:
    rated = ratings(results("perfect", ANCHOR, 50, 0))

    assert 400 < rated["perfect"] < 2000


def test_each_bucket_is_rated_on_its_own_games() -> None:
    games = (
        results("a", ANCHOR, 90, 10, size=(8, 8))
        + results("b", ANCHOR, 60, 40, size=(8, 8))
        + results("a", ANCHOR, 55, 45, size=(16, 16))
        + results("b", ANCHOR, 85, 15, size=(16, 16))
        + results("a", ANCHOR, 70, 30, size=(30, 30))
        + results("b", ANCHOR, 70, 30, size=(30, 30))
    )

    rated = ratings_by_bucket(games)

    assert set(rated) == {"small", "medium", "large"}
    assert all(rated[bucket][ANCHOR] == 0 for bucket in rated)
    assert rated["small"]["a"] > rated["small"]["b"]
    assert rated["medium"]["b"] > rated["medium"]["a"]
    assert rated["large"]["a"] == pytest.approx(rated["large"]["b"], abs=1)
