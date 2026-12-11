"""Running the AI player's decisions off the event loop, with fallbacks.

Every decision of every game goes through one worker thread, so bot moves
never compete with each other for the server's CPU, and the event loop keeps
serving every other game while a model runs. A decision tries the picked AI's
model, then the backup model if that one fails; when both fail, or the time
limit is spent, the move is random and an error is logged. A turn is never
lost to a model.
"""

import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from random import Random

from app.bot.decisions import (
    Position,
    decide_choice,
    decide_mark,
    random_choice,
    random_mark,
)
from app.bot.models import AI, Model

logger = logging.getLogger(__name__)

# Seconds a decision may take before it gives up on the models. With the
# bot's minimum delay it keeps every move within 5 seconds.
TIME_LIMIT_SECONDS = 3.0

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai")


class BotBrain:
    """The decisions of one AI player, run with its model and the backup."""

    def __init__(
        self,
        ai: AI,
        backup: Model | None,
        rng: Random,
        time_limit: float = TIME_LIMIT_SECONDS,
        executor: ThreadPoolExecutor | None = None,
    ) -> None:
        self.ai = ai
        self.backup = backup
        self.rng = rng
        self.time_limit = time_limit
        self._executor = executor or _executor

    async def mark(self, position: Position, opening: bool) -> tuple[int, int]:
        settings = self.ai.settings_for(position.width, position.height)
        return await self._decide(
            lambda model: decide_mark(position, model, settings, opening, self.rng),
            lambda: random_mark(position, self.rng),
        )

    async def choose(self, position: Position) -> int:
        settings = self.ai.settings_for(position.width, position.height)
        return await self._decide(
            lambda model: decide_choice(position, model, settings, self.rng),
            lambda: random_choice(position, self.rng),
        )

    async def _decide[T](
        self, attempt: Callable[[Model], T], last_resort: Callable[[], T]
    ) -> T:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.time_limit
        models = [self.ai.model]
        if self.backup is not None and self.backup is not self.ai.model:
            models.append(self.backup)
        for model in models:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                return await asyncio.wait_for(
                    loop.run_in_executor(self._executor, attempt, model), remaining
                )
            except TimeoutError:
                logger.error("AI model %s too slow: random move", self.ai.name)
                return last_resort()
            except Exception:
                logger.exception("AI model failed (AI %s)", self.ai.name)
        logger.error("every AI model failed (AI %s): random move", self.ai.name)
        return last_resort()
