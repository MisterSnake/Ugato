"""The driver of an AI player: it acts whenever the match waits on it.

It is told about every change to the match (`sync`, with no await since the
change). When the AI player has something to do (get ready during the
preparation, or mark or choose on its own turn with no vote open), it starts
one task: wait a short random delay, decide (off the event loop), and play
through `act`, which applies the move and tells everyone, as a connection's
move would. A task whose moment has passed, because the match changed
meanwhile, plays nothing.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from random import Random
from typing import Any

from app.bot.decisions import Position
from app.bot.runner import BotBrain
from app.games.match import Match, Phase

# A move of the AI player, applied to the match under its name.
type Move = Callable[[Match, str], Any]


@dataclass(frozen=True)
class BotTiming:
    """Seconds the AI player takes: to get ready after the game starts, and to
    move after its turn or choice begins (inference included)."""

    ready: tuple[float, float] = (0.5, 1.5)
    move: tuple[float, float] = (0.5, 1.5)
    time_limit: float = 3.0


class BotDriver:
    def __init__(
        self,
        name: str,
        brain: BotBrain,
        rng: Random,
        act: Callable[[Move], Awaitable[None]],
        timing: BotTiming = BotTiming(),
    ) -> None:
        self.name = name
        self.brain = brain
        self.rng = rng
        self._act = act
        self.timing = timing
        self.marks_played = 0
        self._key: tuple | None = None
        self._task: asyncio.Task[None] | None = None

    def sync(self, match: Match) -> None:
        """Start, keep or drop the AI player's task to match the match."""
        key = self._due(match)
        if key == self._key:
            return
        self.stop()
        self._key = key
        if key is not None:
            self._task = asyncio.create_task(self._play(match, key))

    def stop(self) -> None:
        """Drop the running task. A task that is playing its move right now
        finishes it: it is the one telling everyone."""
        task, self._task, self._key = self._task, None, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()

    def _due(self, match: Match) -> tuple | None:
        """What the AI player has to do now, as a key that changes with it."""
        if match.result is not None or self.name in match.left:
            return None
        if match.preparing:
            if self.name in match.ready_players:
                return None
            return ("ready", match.preparation_epoch)
        if match.vote is None and match.current_player == self.name:
            return ("move", match.turn_serial, match.phase)
        return None

    async def _play(self, match: Match, key: tuple) -> None:
        loop = asyncio.get_running_loop()
        started = loop.time()
        if key[0] == "ready":
            await asyncio.sleep(self.rng.uniform(*self.timing.ready))
            move: Move = lambda m, name: m.ready(name)  # noqa: E731
        else:
            move = await self._decide(match)
            delay = self.rng.uniform(*self.timing.move)
            wait = delay - (loop.time() - started)
            if wait > 0:
                await asyncio.sleep(wait)
        if self._due(match) != key:
            return
        if key[0] == "move" and match.phase is Phase.MARK:
            self.marks_played += 1
        await self._act(move)

    async def _decide(self, match: Match) -> Move:
        position = Position.of(match, self.name)
        if match.phase is Phase.CHOOSE:
            index = await self.brain.choose(position)
            return lambda m, name: m.choose(name, index)
        settings = self.brain.ai.settings_for(position.width, position.height)
        opening = self.marks_played < settings.opening_moves
        row, col = await self.brain.mark(position, opening)
        return lambda m, name: m.mark(name, row, col)
