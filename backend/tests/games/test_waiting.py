"""The wait rules of a game that has not started, without any socket."""

import pytest

from app.games.waiting import Alerted, Expired, WaitWatch


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def make_watch(clock: FakeClock) -> WaitWatch:
    return WaitWatch(
        wait_seconds=300, alert_seconds=60, grace_seconds=0.5, clock=clock
    )


def alert(watch: WaitWatch, clock: FakeClock) -> None:
    """Run the counter down and open the alert."""
    epoch, seconds = watch.deadline()
    clock.advance(seconds)
    assert watch.expire(epoch) == Alerted()


def test_the_deadline_is_the_counter_from_creation(clock: FakeClock) -> None:
    watch = make_watch(clock)
    clock.advance(120)

    _, seconds = watch.deadline()

    assert seconds == 180


def test_the_counter_reaching_zero_opens_the_alert(clock: FakeClock) -> None:
    watch = make_watch(clock)
    epoch, seconds = watch.deadline()
    clock.advance(seconds)

    assert watch.expire(epoch) == Alerted()


def test_the_alert_ends_with_its_grace_window(clock: FakeClock) -> None:
    watch = make_watch(clock)
    alert(watch, clock)

    epoch, seconds = watch.deadline()
    clock.advance(seconds)

    assert seconds == 60.5
    assert watch.expire(epoch) == Expired()
    assert watch.deadline() is None


def test_a_stale_epoch_is_ignored(clock: FakeClock) -> None:
    watch = make_watch(clock)
    stale, _ = watch.deadline()
    alert(watch, clock)

    assert watch.expire(stale) is None
    epoch, _ = watch.deadline()
    watch.keep_waiting()
    assert watch.expire(epoch) is None


def test_the_counter_does_not_run_while_the_alert_is_open(
    clock: FakeClock,
) -> None:
    watch = make_watch(clock)
    alert(watch, clock)
    clock.advance(30)

    watch.keep_waiting()

    _, seconds = watch.deadline()
    assert seconds == 300


def test_keep_waiting_closes_the_alert_and_restarts_the_counter(
    clock: FakeClock,
) -> None:
    watch = make_watch(clock)
    alert(watch, clock)

    assert watch.keep_waiting() is True

    epoch, seconds = watch.deadline()
    assert seconds == 300
    clock.advance(299)
    _, seconds = watch.deadline()
    assert seconds == 1
    clock.advance(1)
    assert watch.expire(epoch) == Alerted()


def test_keep_waiting_without_an_alert_changes_nothing(clock: FakeClock) -> None:
    watch = make_watch(clock)
    clock.advance(100)
    before = watch.deadline()

    assert watch.keep_waiting() is False

    assert watch.deadline() == before


def test_a_start_is_allowed_from_the_first_alert_on(clock: FakeClock) -> None:
    watch = make_watch(clock)
    assert watch.start_allowed() is False

    alert(watch, clock)
    assert watch.start_allowed() is True

    watch.keep_waiting()
    assert watch.start_allowed() is True
