"""The wait rules of a game that has not started yet.

Pure and clock-injected like `Match`, so they are tested without sockets.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

# How long a game may wait before its host is asked what to do.
WAIT_SECONDS = 300
# How long the host has to answer that question.
WAIT_ALERT_SECONDS = 60


@dataclass(frozen=True)
class Alerted:
    """The counter reached 0: the host must now answer a wait alert."""


@dataclass(frozen=True)
class Expired:
    """The wait alert and its grace window ended unanswered."""


class WaitWatch:
    """The wait counter of one waiting game and its host's wait alert."""

    def __init__(
        self,
        wait_seconds: float = WAIT_SECONDS,
        alert_seconds: float = WAIT_ALERT_SECONDS,
        grace_seconds: float = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.wait_seconds = wait_seconds
        self.alert_seconds = alert_seconds
        self._grace_seconds = grace_seconds
        self._clock = clock
        # The counter, while no alert is open.
        self._wait_left = wait_seconds
        self._running_since: float | None = clock()
        # When the open alert ends, grace window excluded.
        self._alert_until: float | None = None
        # Whether at least one alert was sent.
        self._alerted = False
        # Bumped whenever the next deadline changes.
        self.epoch = 0

    def deadline(self) -> tuple[int, float] | None:
        """The epoch and the seconds until the next thing to act on, if any."""
        now = self._clock()
        if self._alert_until is not None:
            return self.epoch, max(0, self._alert_until + self._grace_seconds - now)
        if self._running_since is not None:
            return self.epoch, max(0, self._wait_left - (now - self._running_since))
        return None

    def expire(self, epoch: int) -> Alerted | Expired | None:
        """Act on the deadline that came, unless it is no longer the current one.

        Like `Match.expire_clock`, it does not check the time.
        """
        if self.deadline() is None or epoch != self.epoch:
            return None
        self.epoch += 1
        if self._alert_until is not None:
            self._alert_until = None
            return Expired()
        self._running_since = None
        self._alert_until = self._clock() + self.alert_seconds
        self._alerted = True
        return Alerted()

    def keep_waiting(self) -> bool:
        """Close the open alert and restart the counter. False if none is open."""
        if self._alert_until is None:
            return False
        self._alert_until = None
        self._wait_left = self.wait_seconds
        self._running_since = self._clock()
        self.epoch += 1
        return True

    def start_allowed(self) -> bool:
        """Whether the host may start the game early."""
        return self._alerted


def get_wait_seconds() -> float:
    return WAIT_SECONDS


def get_wait_alert_seconds() -> float:
    return WAIT_ALERT_SECONDS
