"""Inactivity alerts and expulsions over the game socket."""

import asyncio
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from app.games.match import get_alert_seconds, get_idle_seconds
from app.games.registry import GameRegistry
from app.games.ws import get_grace_seconds
from app.main import app
from tests.games.test_ws import (  # noqa: F401 (fixtures)
    Trio,
    client,
    create_message,
    listing,
    mark,
    pending_messages,
    receive_types,
    registry,
    request,
    start_duel,
    start_timed,
    start_trio,
    subscribe,
    types_of,
    use_timers,
)

STILL_HERE = {"type": "still_here"}
CLEARED = {"type": "inactivity_cleared"}


def use_idle(idle: float, alert: float, grace: float = 0) -> None:
    """Make the inactivity counter and its alert last what a test needs."""
    app.dependency_overrides[get_idle_seconds] = lambda: idle
    app.dependency_overrides[get_alert_seconds] = lambda: alert
    app.dependency_overrides[get_grace_seconds] = lambda: grace


def test_the_inactivity_durations_are_the_official_ones_by_default() -> None:
    assert (get_idle_seconds(), get_alert_seconds()) == (60, 20)


def test_only_the_idle_player_is_alerted(client: TestClient) -> None:
    use_idle(idle=0.1, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        start_duel(host, ana)

        assert ana.receive_json() == {"type": "inactivity_alert", "seconds": 30}
        # The alert stops the counter, so no timer can race with the probes.
        assert pending_messages(host) == []
        assert pending_messages(ana) == []


def test_answering_the_alert_clears_it(client: TestClient) -> None:
    use_idle(idle=0.1, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        start_duel(host, ana)
        ana.receive_json()

        ana.send_json(STILL_HERE)

        assert ana.receive_json() == CLEARED
        assert pending_messages(host) == []


def test_an_answer_within_the_grace_window_counts(client: TestClient) -> None:
    use_idle(idle=0.1, alert=0.1, grace=2)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        start_duel(host, ana)
        ana.receive_json()
        # Past the end of the alert, and well within the grace window.
        time.sleep(0.3)

        ana.send_json(STILL_HERE)

        assert ana.receive_json() == CLEARED


def test_an_answer_without_an_alert_gets_no_reply(client: TestClient) -> None:
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as lonely,
    ):
        start_duel(host, ana)

        assert request(ana, STILL_HERE) == []
        assert request(host, STILL_HERE) == []
        assert request(lonely, STILL_HERE) == []
        assert request(lonely, create_message(gameName="Other"))[0]["type"] == (
            "game_created"
        )


ALERT = {"type": "inactivity_alert", "seconds": 30}
REMOVED = {"type": "removed_for_inactivity"}


def assert_closed_for_inactivity(socket: WebSocketTestSession) -> None:
    with pytest.raises(WebSocketDisconnect) as closed:
        socket.receive_json()
    assert closed.value.code == 4000


def assert_told_of_removal(
    socket: WebSocketTestSession, player: str, current: str
) -> dict[str, Any]:
    removed, updated = receive_types(socket, 2)
    assert removed == {"type": "player_removed", "player": player}
    assert updated["type"] == "game_state"
    assert updated["state"]["leftPlayers"] == [player]
    assert updated["state"]["currentPlayer"] == current
    return updated["state"]


def test_an_unanswered_alert_expels_the_player(client: TestClient) -> None:
    use_idle(idle=0.1, alert=0.1)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as luis,
    ):
        start_trio(host, ana, luis)
        assert ana.receive_json()["type"] == "inactivity_alert"

        assert ana.receive_json() == REMOVED
        assert_closed_for_inactivity(ana)
        for socket in (host, luis):
            assert_told_of_removal(socket, "Ana", current="Esteban")


def test_a_second_zero_in_the_same_turn_expels_the_player(
    client: TestClient,
) -> None:
    use_idle(idle=0.1, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as luis,
    ):
        start_trio(host, ana, luis)
        assert ana.receive_json() == ALERT
        ana.send_json(STILL_HERE)
        assert ana.receive_json() == CLEARED

        # No second alert comes first.
        assert ana.receive_json() == REMOVED
        assert_closed_for_inactivity(ana)
        for socket in (host, luis):
            assert_told_of_removal(socket, "Ana", current="Esteban")


def test_a_zero_on_a_later_turn_alerts_the_player_again(
    client: TestClient, registry: GameRegistry
) -> None:
    use_idle(idle=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        start_duel(host, ana)
        match = registry.list()[0].match
        for row in range(3):
            # Esteban plays at once, but his counter must not race with that.
            match.idle_left["Esteban"] = 100
            assert ana.receive_json() == ALERT
            ana.send_json(STILL_HERE)
            assert ana.receive_json() == CLEARED
            ana.send_json(mark(row, 0))
            for socket in (ana, host):
                state = socket.receive_json()
                assert state["type"] == "game_state"
                assert state["state"]["leftPlayers"] == []
            host.send_json(mark(row, 1))
            for socket in (ana, host):
                assert socket.receive_json()["type"] == "game_state"


def test_an_expulsion_off_turn_keeps_the_turn(
    client: TestClient, registry: GameRegistry
) -> None:
    use_idle(idle=0.1, alert=0.3)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as luis,
    ):
        start_trio(host, ana, luis)
        match = registry.list()[0].match
        match.idle_left.update({"Esteban": 100, "Luis": 100})
        assert ana.receive_json()["type"] == "inactivity_alert"
        # A move does not close the alert, and passes the turn to Esteban.
        ana.send_json(mark(0, 0))
        for socket in (ana, host, luis):
            assert socket.receive_json()["type"] == "game_state"

        assert ana.receive_json() == REMOVED
        assert_closed_for_inactivity(ana)
        for socket in (host, luis):
            assert_told_of_removal(socket, "Ana", current="Esteban")


def test_an_expulsion_that_leaves_one_player_ends_the_game(
    client: TestClient, registry: GameRegistry
) -> None:
    use_idle(idle=0.1, alert=0.1)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as watcher,
    ):
        start_duel(host, ana)
        subscribe(watcher)

        assert ana.receive_json()["type"] == "inactivity_alert"
        assert ana.receive_json() == REMOVED
        assert_closed_for_inactivity(ana)
        (over,) = receive_types(host, 1)
        assert over["type"] == "game_over"
        assert (over["winners"], over["reason"]) == (["Esteban"], "last_player")
        assert registry.list() == []
        assert pending_messages(watcher) == [listing()]


def test_the_counter_runs_out_before_the_clock_it_matches(
    client: TestClient,
) -> None:
    use_timers(start=0.2, increment=0.2, grace=0.1)
    app.dependency_overrides[get_idle_seconds] = lambda: 0.2
    app.dependency_overrides[get_alert_seconds] = lambda: 30
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        start_timed(host, ana)

        alert, timed_out, updated = receive_types(ana, 3)

        assert alert == ALERT
        assert timed_out == {"type": "turn_timed_out", "player": "Ana"}
        assert updated["state"]["currentPlayer"] == "Esteban"


def test_the_close_after_an_expulsion_does_not_leave_again() -> None:
    async def scenario() -> None:
        game = Trio()
        await game.start()
        match = game.registry.list()[0].match

        await game.sessions["Ana"].expel()
        sent = game.sent_counts()
        await game.sessions["Ana"].close()

        assert game.sent_counts() == sent
        assert match.left == {"Ana"}
        assert types_of(game.sockets["Ana"].sent)[-1] == "removed_for_inactivity"
        assert types_of(game.sockets["Luis"].sent)[-2:] == [
            "player_removed",
            "game_state",
        ]

    asyncio.run(scenario())
