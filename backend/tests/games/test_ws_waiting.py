"""Wait alerts, keeping waiting and the end of an unanswered game, over the socket."""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from app.games.lobby import LobbyHub
from app.games.registry import GameRegistry
from app.games.rooms import GameRooms
from app.games.waiting import get_wait_alert_seconds, get_wait_seconds
from app.games.ws import ClientSession, Timing, get_grace_seconds
from app.main import app
from tests.games.test_ws import (  # noqa: F401 (fixtures)
    GAME_CANCELLED,
    GAME_CLOSED,
    LEAVE,
    LUIS_JOINS,
    RecordingSocket,
    client,
    create_message,
    empty_state,
    join_message,
    listing,
    pending_messages,
    registry,
    request,
    subscribe,
    types_of,
)

KEEP_WAITING = {"type": "keep_waiting"}
CLEARED = {"type": "wait_cleared"}


def use_wait(wait: float, alert: float, grace: float = 0) -> None:
    """Make the wait counter and its alert last what a test needs."""
    app.dependency_overrides[get_wait_seconds] = lambda: wait
    app.dependency_overrides[get_wait_alert_seconds] = lambda: alert
    app.dependency_overrides[get_grace_seconds] = lambda: grace


def test_the_wait_durations_are_the_official_ones_by_default() -> None:
    assert (get_wait_seconds(), get_wait_alert_seconds()) == (300, 60)


def test_only_the_host_is_alerted(client: TestClient) -> None:
    use_wait(wait=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())

        assert host.receive_json()["type"] == "game_updated"
        assert host.receive_json() == {"type": "wait_alert", "seconds": 30}
        assert pending_messages(ana) == []
        assert pending_messages(host) == []


def test_joins_and_leaves_do_not_delay_the_alert(client: TestClient) -> None:
    use_wait(wait=0.6, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        created_at = time.monotonic()
        request(host, create_message(maxPlayers=3))
        time.sleep(0.4)
        request(ana, join_message())
        request(ana, LEAVE)

        messages = [host.receive_json() for _ in range(3)]

        # A counter restarted by the join would alert at 1.0 s at the earliest.
        assert time.monotonic() - created_at < 0.9
        assert [m["type"] for m in messages] == [
            "game_updated",
            "game_updated",
            "wait_alert",
        ]


def test_no_alert_after_a_cancel(client: TestClient) -> None:
    use_wait(wait=0.1, alert=30)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        request(host, {"type": "cancel_game"})
        time.sleep(0.3)

        assert pending_messages(host) == []


def test_no_alert_after_the_game_fills_up(client: TestClient) -> None:
    use_wait(wait=0.2, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        request(host, create_message(maxPlayers=2))
        request(ana, join_message())
        pending_messages(host)
        time.sleep(0.4)

        assert pending_messages(host) == []


def test_no_alert_after_the_host_disconnects() -> None:
    socket = RecordingSocket()
    session = ClientSession(
        socket,
        GameRegistry(),
        LobbyHub(),
        GameRooms(),
        timing=Timing(wait_seconds=0.05, wait_alert_seconds=30),
    )

    async def create_then_disconnect() -> None:
        await session.handle(create_message(maxPlayers=3))
        await session.close()
        await asyncio.sleep(0.15)

    asyncio.run(create_then_disconnect())

    assert [message["type"] for message in socket.sent] == ["game_created"]


def test_keep_waiting_clears_the_alert(client: TestClient) -> None:
    use_wait(wait=0.1, alert=30)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        assert host.receive_json()["type"] == "wait_alert"

        assert request(host, KEEP_WAITING) == [CLEARED]


def test_keep_waiting_within_the_grace_window_counts(client: TestClient) -> None:
    use_wait(wait=0.1, alert=0.1, grace=2)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        assert host.receive_json()["type"] == "wait_alert"
        # Past the end of the alert, and well within the grace window.
        time.sleep(0.3)

        assert request(host, KEEP_WAITING) == [CLEARED]


def test_the_next_alert_comes_a_full_period_after_keeping_waiting(
    client: TestClient,
) -> None:
    use_wait(wait=0.4, alert=30)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        assert host.receive_json()["type"] == "wait_alert"
        request(host, KEEP_WAITING)
        cleared_at = time.monotonic()

        assert host.receive_json()["type"] == "wait_alert"
        assert time.monotonic() - cleared_at >= 0.35


def test_keep_waiting_without_an_alert_gets_no_reply(client: TestClient) -> None:
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as lonely,
    ):
        request(host, create_message(maxPlayers=3))

        assert request(host, KEEP_WAITING) == []
        assert request(lonely, KEEP_WAITING) == []


def test_keep_waiting_from_a_joined_player_gets_no_reply(
    client: TestClient,
) -> None:
    use_wait(wait=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())
        assert host.receive_json()["type"] == "game_updated"
        assert host.receive_json()["type"] == "wait_alert"

        assert request(ana, KEEP_WAITING) == []
        # The host's alert is still open.
        assert request(host, KEEP_WAITING) == [CLEARED]


def assert_closed_for_waiting(socket: WebSocketTestSession) -> None:
    with pytest.raises(WebSocketDisconnect) as closed:
        socket.receive_json()
    assert closed.value.code == 4001


def test_an_unanswered_alert_closes_the_game_and_the_host(
    client: TestClient,
) -> None:
    use_wait(wait=0.3, alert=0.1)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as watcher,
        client.websocket_connect("/api/ws") as other,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())
        subscribe(watcher)

        assert [host.receive_json()["type"] for _ in range(3)] == [
            "game_updated",
            "wait_alert",
            "wait_expired",
        ]
        assert_closed_for_waiting(host)
        assert ana.receive_json() == GAME_CLOSED
        assert watcher.receive_json() == listing()
        # The host's own close found no game, so nobody hears of it twice.
        assert pending_messages(watcher) == []
        assert pending_messages(ana) == []
        assert request(other, create_message())[0]["type"] == "game_created"


def test_cancelling_during_the_alert_keeps_the_connection(
    client: TestClient,
) -> None:
    use_wait(wait=0.1, alert=0.3)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        assert host.receive_json()["type"] == "wait_alert"

        assert request(host, {"type": "cancel_game"}) == [GAME_CANCELLED]
        time.sleep(0.5)

        assert pending_messages(host) == []


def test_filling_up_during_the_alert_starts_the_game(client: TestClient) -> None:
    use_wait(wait=0.3, alert=0.3)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as luis,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())
        assert host.receive_json()["type"] == "game_updated"
        assert host.receive_json()["type"] == "wait_alert"

        request(luis, join_message(**LUIS_JOINS))
        time.sleep(0.5)

        assert types_of(pending_messages(host)) == ["game_updated", "game_started"]


START = {"type": "start_game"}
START_UNAVAILABLE = {"type": "error", "code": "start_unavailable"}
NOT_ENOUGH_PLAYERS = {"type": "error", "code": "not_enough_players"}


def wait_for_alert(host: WebSocketTestSession) -> None:
    """Read the host's messages up to its wait alert."""
    while host.receive_json()["type"] != "wait_alert":
        pass


def test_the_host_starts_the_game_from_the_alert(client: TestClient) -> None:
    use_wait(wait=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as watcher,
    ):
        request(host, create_message(maxPlayers=4))
        request(ana, join_message())
        wait_for_alert(host)
        subscribe(watcher)

        host_messages = request(host, START)
        ana_messages = pending_messages(ana)

        started = {"type": "game_started", "state": empty_state("Ana", "Esteban")}
        for messages in (host_messages, ana_messages):
            assert types_of(messages) == ["game_updated", "game_started"]
            assert messages[0]["game"]["maxPlayers"] == 2
            assert messages[1] == started
        (listed,) = pending_messages(watcher)
        assert [(g["status"], g["maxPlayers"]) for g in listed["games"]] == [
            ("playing", 2)
        ]


def test_the_host_starts_the_game_after_keeping_waiting(
    client: TestClient,
) -> None:
    use_wait(wait=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as luis,
    ):
        request(host, create_message(maxPlayers=5))
        request(ana, join_message())
        request(luis, join_message(**LUIS_JOINS))
        wait_for_alert(host)
        assert request(host, KEEP_WAITING) == [CLEARED]

        messages = request(host, START)

        assert types_of(messages) == ["game_updated", "game_started"]
        assert messages[0]["game"]["maxPlayers"] == 3
        assert messages[1]["state"]["turnOrder"] == ["Ana", "Esteban", "Luis"]


def test_no_start_before_the_first_alert(client: TestClient) -> None:
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())
        pending_messages(host)

        assert request(host, START) == [START_UNAVAILABLE]
        assert pending_messages(ana) == []


def test_a_joined_player_cannot_start_the_game(client: TestClient) -> None:
    use_wait(wait=0.3, alert=30)
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
    ):
        request(host, create_message(maxPlayers=3))
        request(ana, join_message())
        wait_for_alert(host)

        assert request(ana, START) == [START_UNAVAILABLE]
        assert pending_messages(host) == []


def test_no_start_after_the_game_started(client: TestClient) -> None:
    with (
        client.websocket_connect("/api/ws") as host,
        client.websocket_connect("/api/ws") as ana,
        client.websocket_connect("/api/ws") as lonely,
    ):
        request(host, create_message(maxPlayers=2))
        request(ana, join_message())
        pending_messages(host)

        assert request(host, START) == [START_UNAVAILABLE]
        assert request(lonely, START) == [START_UNAVAILABLE]
        assert pending_messages(ana) == []


def test_a_lone_host_cannot_start_and_the_alert_goes_on(
    client: TestClient,
) -> None:
    use_wait(wait=0.1, alert=0.4)
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))
        wait_for_alert(host)
        alerted_at = time.monotonic()
        time.sleep(0.2)

        assert request(host, START) == [NOT_ENOUGH_PLAYERS]

        assert host.receive_json() == {"type": "wait_expired"}
        # A restarted alert would end 0.6 s after the first one at the earliest.
        assert time.monotonic() - alerted_at < 0.55


def test_an_unavailable_start_is_reported_before_missing_players(
    client: TestClient,
) -> None:
    with client.websocket_connect("/api/ws") as host:
        request(host, create_message(maxPlayers=3))

        assert request(host, START) == [START_UNAVAILABLE]
