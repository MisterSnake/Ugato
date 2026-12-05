"""The inactivity counter of each player, its alerts and the expulsion rules."""

from dataclasses import dataclass

import pytest

from app.games.match import Alerted, Expelled, Match
from app.games.models import TimerMode
from tests.games.boards import parse_board
from tests.games.matches import begin_play
from tests.games.randomness import FixedOrder


@dataclass
class FakeClock:
    """A clock the test moves by hand."""

    now: float = 1000.0

    def __call__(self) -> float:
        return self.now


# "R" completes two Us by marking (1, 2).
TWO_US = "R.R.R/RR.RR/....."


def idle_match(
    mode: TimerMode = TimerMode.NONE, *order: str
) -> tuple[Match, FakeClock]:
    """A match on an empty 12 x 8 board, with a fake clock and 60-second counters."""
    order = order or ("Ana", "Esteban", "Luis")
    clock = FakeClock()
    match = Match(
        order,
        12,
        8,
        FixedOrder(*order),
        clock=clock,
        vote_seconds=30,
        timer=mode,
        idle_seconds=60,
        alert_seconds=20,
    )
    return begin_play(match), clock


def counters(match: Match) -> dict[str, float]:
    return {player: match.idle_time_left(player) for player in match.turn_order}


@pytest.mark.parametrize("mode", list(TimerMode))
def test_every_counter_starts_at_sixty_seconds(mode: TimerMode) -> None:
    match, _ = idle_match(mode)

    assert counters(match) == {"Ana": 60, "Esteban": 60, "Luis": 60}


def test_the_counter_runs_only_for_the_current_player() -> None:
    match, clock = idle_match()

    clock.now += 45

    assert counters(match) == {"Ana": 15, "Esteban": 60, "Luis": 60}


def test_the_counter_runs_in_the_choose_phase() -> None:
    match, clock = idle_match(TimerMode.NONE, "R", "B")
    match.board = [row + [None] * 7 for row in parse_board(TWO_US)] + [
        [None] * 12 for _ in range(5)
    ]
    clock.now += 10

    match.mark("R", 1, 2)
    clock.now += 10

    assert match.phase == "choose"
    assert match.idle_time_left("R") == 40


def test_the_counter_freezes_on_the_other_players_turns() -> None:
    match, clock = idle_match()
    match.mark("Ana", 0, 0)

    clock.now += 30

    assert counters(match) == {"Ana": 60, "Esteban": 30, "Luis": 60}


def test_the_counter_never_shows_less_than_zero() -> None:
    match, clock = idle_match()

    clock.now += 61

    assert match.idle_time_left("Ana") == 0


def esteban_proposes_at_forty() -> tuple[Match, FakeClock]:
    """It is Esteban's turn, with his counter at 40 s, and he proposes ending."""
    match, clock = idle_match()
    match.mark("Ana", 0, 0)
    clock.now += 20
    match.propose_end("Esteban")
    return match, clock


def test_an_open_vote_freezes_the_proposer_counter() -> None:
    match, clock = esteban_proposes_at_forty()

    clock.now += 20

    assert match.idle_time_left("Esteban") == 40


@pytest.mark.parametrize("expires", [False, True])
def test_the_counter_resumes_from_the_same_value_after_a_failed_vote(
    expires: bool,
) -> None:
    match, clock = esteban_proposes_at_forty()
    clock.now += 20
    if expires:
        match.expire_vote(match.vote.id)
    else:
        match.vote_end("Ana", False)
        match.vote_end("Luis", False)

    clock.now += 5

    assert match.current_player == "Esteban"
    assert match.idle_time_left("Esteban") == 35


def test_voting_in_another_player_vote_does_not_touch_the_counter() -> None:
    match, clock = idle_match()
    match.mark("Ana", 0, 0)
    match.propose_end("Esteban")
    match.idle_left["Ana"] = 30

    match.vote_end("Ana", False)
    clock.now += 5

    assert match.idle_time_left("Ana") == 30


def test_a_finished_match_runs_no_counter() -> None:
    match, clock = idle_match(TimerMode.NONE, "Ana", "Esteban")
    clock.now += 10

    match.leave("Esteban")
    clock.now += 10

    assert counters(match) == {"Ana": 50, "Esteban": 60}


def test_a_mark_that_ends_the_turn_resets_the_counter() -> None:
    match, clock = idle_match()
    clock.now += 48

    match.mark("Ana", 0, 0)

    assert match.current_player == "Esteban"
    assert match.idle_time_left("Ana") == 60


def two_us_match(mode: TimerMode = TimerMode.NONE) -> tuple[Match, FakeClock]:
    """"R" moves first and completes two Us by marking (1, 2)."""
    match, clock = idle_match(mode, "R", "B")
    match.board = [row + [None] * 7 for row in parse_board(TWO_US)] + [
        [None] * 12 for _ in range(5)
    ]
    return match, clock


def test_a_choice_of_the_player_resets_the_counter() -> None:
    match, clock = two_us_match()
    match.mark("R", 1, 2)
    clock.now += 25

    match.choose("R", 1)

    assert match.current_player == "B"
    assert match.idle_time_left("R") == 60


def test_a_move_after_an_alert_still_resets_the_counter() -> None:
    match, clock = idle_match()
    clock.now += 60
    match.expire_inactivity(match.idle_epoch)
    match.answer_alert("Ana")
    clock.now += 20

    match.mark("Ana", 0, 0)

    assert match.idle_time_left("Ana") == 60


def test_idle_time_adds_up_across_turns_lost_to_the_clock() -> None:
    match, clock = idle_match(TimerMode.FAST, "Ana", "Esteban")
    clock.now += 10

    match.expire_clock(match.clock_epoch)
    assert match.idle_time_left("Ana") == 50
    match.mark("Esteban", 0, 0)
    clock.now += 4

    assert match.idle_time_left("Ana") == 46


def test_a_u_chosen_by_the_server_does_not_reset_the_counter() -> None:
    match, clock = two_us_match(TimerMode.NORMAL)
    clock.now += 10
    match.mark("R", 1, 2)
    clock.now += 5

    match.expire_clock(match.clock_epoch)
    assert match.current_player == "B"
    clock.now += 30

    assert match.idle_time_left("R") == 45
    match.mark("B", 7, 0)
    clock.now += 5
    assert match.idle_time_left("R") == 40


def test_the_deadline_is_the_time_left_on_the_running_counter() -> None:
    match, clock = idle_match()
    clock.now += 15

    assert match.inactivity_deadline() == (match.idle_epoch, 45)


def test_no_counter_runs_during_a_vote() -> None:
    match, _ = idle_match()

    match.propose_end("Ana")

    assert match.inactivity_deadline() is None


def test_a_stale_epoch_is_ignored() -> None:
    match, clock = idle_match()
    stale = match.idle_epoch
    match.mark("Ana", 0, 0)
    clock.now += 60

    assert match.expire_inactivity(stale) is None
    assert match.alerts_received == {"Ana": 0, "Esteban": 0, "Luis": 0}


def run_out(match: Match, clock: FakeClock) -> object:
    """Let the running counter reach 0 and act on it."""
    clock.now += match.inactivity_deadline()[1]
    return match.expire_inactivity(match.idle_epoch)


def test_reaching_zero_alerts_the_player() -> None:
    match, clock = idle_match()

    assert run_out(match, clock) == Alerted("Ana")
    assert match.alerts_received == {"Ana": 1, "Esteban": 0, "Luis": 0}


def test_the_counter_stops_while_the_alert_is_open() -> None:
    match, clock = idle_match()
    run_out(match, clock)

    clock.now += 10

    assert match.inactivity_deadline() is None
    assert match.idle_time_left("Ana") == 0
    assert match.current_player == "Ana"


def test_a_second_zero_in_the_same_turn_expels_the_player() -> None:
    match, clock = idle_match()
    run_out(match, clock)
    match.answer_alert("Ana")

    assert run_out(match, clock) == Expelled("Ana")
    assert match.alerts_received["Ana"] == 1


def test_a_zero_after_two_alerts_expels_the_player() -> None:
    match, clock = idle_match()
    match.alerts_received["Ana"] = 2

    assert run_out(match, clock) == Expelled("Ana")
    assert match.alerts_received["Ana"] == 2


def test_an_open_alert_has_a_deadline_of_its_own() -> None:
    match, clock = idle_match()
    run_out(match, clock)

    clock.now += 8

    assert match.alert_deadlines() == {"Ana": 12}


def test_an_alert_survives_a_turn_lost_to_the_clock() -> None:
    match, clock = idle_match(TimerMode.SLOW, "Ana", "Esteban")
    run_out(match, clock)

    assert match.expire_clock(match.clock_epoch) is not None
    clock.now += 5

    assert match.current_player == "Esteban"
    assert match.alert_deadlines() == {"Ana": 15}


def test_answering_resets_the_counter_and_runs_it_on_the_own_turn() -> None:
    match, clock = idle_match()
    run_out(match, clock)
    clock.now += 8

    assert match.answer_alert("Ana") is True
    clock.now += 5

    assert match.alert_deadlines() == {}
    assert match.idle_time_left("Ana") == 55


def test_answering_off_turn_keeps_the_counter_frozen_at_sixty() -> None:
    match, clock = idle_match(TimerMode.SLOW, "Ana", "Esteban")
    run_out(match, clock)
    match.expire_clock(match.clock_epoch)

    assert match.answer_alert("Ana") is True
    clock.now += 10

    assert counters(match) == {"Ana": 60, "Esteban": 50}


def test_answering_without_an_open_alert_changes_nothing() -> None:
    match, clock = idle_match()
    clock.now += 30
    before = (match.idle_epoch, counters(match))

    assert match.answer_alert("Ana") is False
    assert match.answer_alert("Esteban") is False
    assert (match.idle_epoch, counters(match)) == before


def test_an_unanswered_alert_expels_the_player() -> None:
    match, clock = idle_match()
    run_out(match, clock)
    clock.now += 20

    assert match.expire_alert("Ana") == Expelled("Ana")


def test_an_answered_alert_does_not_expel() -> None:
    match, clock = idle_match()
    run_out(match, clock)
    match.answer_alert("Ana")

    assert match.expire_alert("Ana") is None
    assert match.expire_alert("Esteban") is None


def test_several_players_can_have_open_alerts() -> None:
    match, clock = idle_match(TimerMode.SLOW, "Ana", "Esteban")
    run_out(match, clock)
    match.expire_clock(match.clock_epoch)
    match.idle_left["Esteban"] = 5

    assert run_out(match, clock) == Alerted("Esteban")
    assert match.alert_deadlines() == {"Ana": 15, "Esteban": 20}


def test_leaving_closes_the_open_alert() -> None:
    match, clock = idle_match()
    run_out(match, clock)

    match.leave("Ana")

    assert match.alert_deadlines() == {}
    assert match.current_player == "Esteban"
