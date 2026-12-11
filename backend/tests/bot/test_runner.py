"""Decisions off the event loop, the time limit and the fallback chain."""

import asyncio
import logging
import time
from random import Random

import pytest

from app.bot.decisions import Position
from app.bot.models import AI, BUCKETS
from app.bot.runner import BotBrain
from app.bot.sampling import SamplingSettings
from tests.bot.fakes import BrokenModel, NeighbourModel, SlowModel
from tests.games.boards import parse_board

SURROUNDED = "......../......../....B.../...B.B../....B.../......../......../........"
NARROW = dict.fromkeys(BUCKETS, SamplingSettings(band=0.9))


def position() -> Position:
    return Position(
        board=parse_board(SURROUNDED),
        turn_order=("A", "B"),
        scores={"A": 0, "B": 0},
        left=frozenset(),
        player="B",
        candidates=(),
    )


def brain(model, backup=None, time_limit: float = 3.0) -> BotBrain:
    return BotBrain(AI("picked", model, NARROW), backup, Random(0), time_limit)


def test_the_picked_model_decides() -> None:
    assert asyncio.run(brain(NeighbourModel()).mark(position(), opening=False)) == (3, 4)


def test_a_broken_picked_model_falls_back_to_the_backup() -> None:
    broken = BrokenModel()

    move = asyncio.run(brain(broken, backup=NeighbourModel()).mark(position(), False))

    assert move == (3, 4)
    assert broken.calls == 1


def test_when_every_model_fails_the_move_is_random_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR):
        row, col = asyncio.run(brain(BrokenModel(), backup=BrokenModel()).mark(position(), False))

    assert position().board[row][col] is None
    assert "every AI model failed" in caplog.text


def test_a_model_slower_than_the_limit_still_yields_a_move_in_time() -> None:
    started = time.monotonic()

    row, col = asyncio.run(brain(SlowModel(2.0), time_limit=0.3).mark(position(), False))

    assert time.monotonic() - started < 1.0
    assert position().board[row][col] is None


def test_the_event_loop_keeps_running_while_a_model_computes() -> None:
    async def scenario() -> list[str]:
        events: list[str] = []

        async def other_game() -> None:
            await asyncio.sleep(0.05)
            events.append("other game served")

        async def ai_move() -> None:
            await brain(SlowModel(0.5, NeighbourModel())).mark(position(), False)
            events.append("ai moved")

        await asyncio.gather(ai_move(), other_game())
        return events

    assert asyncio.run(scenario()) == ["other game served", "ai moved"]
