"""The preparation phase at the start of every match."""

import copy
from dataclasses import dataclass

import pytest

from app.games.match import (
    EndReason,
    Match,
    MatchResult,
    game_over_payload,
    match_state,
)
from app.games.models import TimerMode
from app.games.validation import ValidationError
from tests.games.randomness import FixedOrder


@dataclass
class FakeClock:
    """A clock the test moves by hand."""

    now: float = 1000.0

    def __call__(self) -> float:
        return self.now


def preparing_match(
    mode: TimerMode = TimerMode.NONE, *order: str
) -> tuple[Match, FakeClock]:
    """A new match with a fake clock and a 30-second preparation."""
    order = order or ("Ana", "Esteban", "Luis")
    clock = FakeClock()
    match = Match(
        order,
        12,
        8,
        FixedOrder(*order),
        clock=clock,
        timer=mode,
        idle_seconds=60,
        preparation_seconds=30,
    )
    return match, clock


def test_a_new_match_is_preparing() -> None:
    match, _ = preparing_match()

    assert match.preparing
    assert match_state(match, "Ana")["preparation"] == {
        "secondsLeft": 30,
        "ready": 0,
        "total": 3,
        "youReady": False,
    }


def test_the_seconds_left_of_the_preparation_are_rounded_up() -> None:
    match, clock = preparing_match()

    clock.now += 12.4

    assert match_state(match, "Ana")["preparation"]["secondsLeft"] == 18


def test_no_clock_or_counter_runs_during_the_preparation() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)

    clock.now += 20

    assert {p: match.time_left(p) for p in match.turn_order} == {
        "Ana": 30,
        "Esteban": 30,
        "Luis": 30,
    }
    assert {p: match.idle_time_left(p) for p in match.turn_order} == {
        "Ana": 60,
        "Esteban": 60,
        "Luis": 60,
    }
    assert match.clock_deadline() is None
    assert match.inactivity_deadline() is None


def test_a_player_gets_ready_once() -> None:
    match, _ = preparing_match()

    assert match.ready("Esteban")
    assert not match.ready("Esteban")

    assert match.preparing
    assert match_state(match, "Esteban")["preparation"]["ready"] == 1
    assert match_state(match, "Esteban")["preparation"]["youReady"]
    assert not match_state(match, "Ana")["preparation"]["youReady"]


def test_the_last_player_to_get_ready_begins_play() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    match.ready("Esteban")
    match.ready("Luis")

    assert match.ready("Ana")

    assert not match.preparing
    assert match_state(match, "Ana")["preparation"] is None
    clock.now += 4
    assert match.time_left("Ana") == 26
    assert match.idle_time_left("Ana") == 56
    assert match.clock_deadline() is not None
    assert match.inactivity_deadline() is not None


def test_getting_ready_after_play_began_changes_nothing() -> None:
    match, _ = preparing_match()
    for player in ("Ana", "Esteban"):
        match.ready(player)
    match.ready("Luis")

    assert not match.ready("Luis")
    assert match.ready_players == {"Ana", "Esteban", "Luis"}


def test_the_preparation_deadline_is_its_time_left() -> None:
    match, clock = preparing_match()

    clock.now += 12

    epoch, seconds = match.preparation_deadline()
    assert seconds == 18


def test_expiring_the_preparation_begins_play() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    epoch, _ = match.preparation_deadline()
    clock.now += 30

    match.expire_preparation(epoch)

    assert not match.preparing
    assert match.preparation_deadline() is None
    clock.now += 4
    assert match.time_left("Ana") == 26
    assert match.inactivity_deadline() is not None


def test_a_stale_preparation_expiry_changes_nothing() -> None:
    match, _ = preparing_match()
    epoch, _ = match.preparation_deadline()

    match.expire_preparation(epoch + 1)

    assert match.preparing


def test_expiring_after_play_began_changes_nothing() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    epoch, _ = match.preparation_deadline()
    for player in ("Ana", "Esteban", "Luis"):
        match.ready(player)
    clock.now += 5
    turn = match.clock_deadline()

    match.expire_preparation(epoch)

    assert match.clock_deadline() == turn


@pytest.mark.parametrize(
    "move",
    [
        lambda match, player: match.mark(player, 0, 0),
        lambda match, player: match.choose(player, 0),
        lambda match, player: match.propose_end(player),
    ],
    ids=["mark", "choose", "propose_end"],
)
@pytest.mark.parametrize("player", ["Ana", "Esteban"])
def test_moves_are_rejected_during_the_preparation(move, player: str) -> None:
    """Even out of turn: preparation is checked before the turn."""
    match, _ = preparing_match()
    before = copy.deepcopy(vars(match))

    with pytest.raises(ValidationError) as excinfo:
        move(match, player)

    assert (excinfo.value.code, excinfo.value.field) == ("game_preparing", None)
    assert vars(match) == before


def test_the_only_player_not_ready_leaving_begins_play() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    match.ready("Ana")
    match.ready("Esteban")

    match.leave("Luis")

    assert not match.preparing
    assert match.result is None
    clock.now += 4
    assert match.time_left("Ana") == 26


def test_a_player_leaving_during_the_preparation_keeps_its_deadline() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    match.ready("Ana")
    match.ready("Luis")
    clock.now += 12
    deadline = match.preparation_deadline()

    match.leave("Luis")

    assert match.preparation_deadline() == deadline
    assert match_state(match, "Ana")["preparation"] == {
        "secondsLeft": 18,
        "ready": 1,
        "total": 2,
        "youReady": True,
    }
    assert match.clock_deadline() is None
    assert match.inactivity_deadline() is None


def test_play_skips_a_first_player_who_left_during_the_preparation() -> None:
    match, clock = preparing_match(TimerMode.NORMAL)
    match.leave("Ana")
    assert match.clock_deadline() is None
    epoch, _ = match.preparation_deadline()

    match.expire_preparation(epoch)

    assert match.current_player == "Esteban"
    clock.now += 4
    assert match.time_left("Esteban") == 26
    assert match.time_left("Ana") == 30


def test_a_two_player_match_left_during_the_preparation_is_abandoned() -> None:
    match, _ = preparing_match(TimerMode.NORMAL, "Ana", "Esteban")
    match.ready("Esteban")

    match.leave("Ana")

    assert match.result == MatchResult([], EndReason.ABANDONED)
    assert match.preparation_deadline() is None
    assert match.clock_deadline() is None
    assert match.inactivity_deadline() is None
    payload = game_over_payload(match)
    assert (payload["reason"], payload["winners"]) == ("abandoned", [])
    assert payload["scores"] == {"Ana": 0, "Esteban": 0}


def test_expiring_reports_whether_play_began() -> None:
    match, _ = preparing_match()
    epoch, _ = match.preparation_deadline()

    assert not match.expire_preparation(epoch + 1)
    assert match.expire_preparation(epoch)
    assert not match.expire_preparation(epoch)
