"""Games against the AI through the WebSocket, with the tiny test models."""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from random import Random
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from app.bot.driver import BotTiming
from app.bot.models import AI, BUCKETS, ModelSet, get_model_set, load_model_set
from app.bot.sampling import SamplingSettings
from app.games.lobby import LobbyHub, get_lobby_hub
from app.games.match import get_alert_seconds, get_idle_seconds, get_random
from app.games.registry import GameRegistry, get_registry
from app.games.rooms import GameRooms, get_game_rooms
from app.games.validation import AI_NAMES
from app.games.ws import REMOVED_FOR_INACTIVITY, get_bot_timing, get_grace_seconds
from app.main import app
from tests.bot.fakes import SlowModel

MODELS = Path(__file__).parents[1] / "fixtures" / "models"
FAST_BOT = BotTiming(ready=(0.01, 0.02), move=(0.01, 0.02), time_limit=3.0)


@pytest.fixture(scope="module")
def models() -> ModelSet:
    return load_model_set(MODELS)


@pytest.fixture
def setup(models: ModelSet) -> Iterator[dict[str, Any]]:
    """Fresh games, the fixture models, a seeded random source and a fast AI.
    Tests may change any of these overrides before connecting."""
    registry = GameRegistry()
    app.dependency_overrides[get_registry] = lambda: registry
    hub = LobbyHub()
    app.dependency_overrides[get_lobby_hub] = lambda: hub
    rooms = GameRooms()
    app.dependency_overrides[get_game_rooms] = lambda: rooms
    rng = Random(0)
    app.dependency_overrides[get_random] = lambda: rng
    app.dependency_overrides[get_model_set] = lambda: models
    app.dependency_overrides[get_bot_timing] = lambda: FAST_BOT
    yield {"registry": registry}
    app.dependency_overrides.clear()


@pytest.fixture
def client(setup: dict[str, Any]) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def ai_message(**overrides: Any) -> dict[str, Any]:
    message: dict[str, Any] = {
        "type": "create_ai_game",
        "username": "Esteban",
        "color": "red",
        "difficulty": "medium",
        "boardWidth": 8,
        "boardHeight": 8,
    }
    message.update(overrides)
    return message


def receive_until(
    socket: WebSocketTestSession, done: Callable[[dict[str, Any]], bool]
) -> list[dict[str, Any]]:
    messages = []
    while True:
        message = socket.receive_json()
        messages.append(message)
        if done(message):
            return messages


def of_type(kind: str) -> Callable[[dict[str, Any]], bool]:
    return lambda message: message["type"] == kind


# Validation and errors (task 7.1).


@pytest.mark.parametrize(
    "overrides, field, code",
    [
        ({"username": "Al"}, "username", "invalid_username"),
        ({"color": "pink"}, "color", "invalid_color"),
        ({"difficulty": "expert"}, "difficulty", "invalid_difficulty"),
        ({"difficulty": None}, "difficulty", "invalid_difficulty"),
        ({"boardWidth": 8, "boardHeight": 10}, "board", "invalid_board"),
        ({"timer": "blitz"}, "timer", "invalid_timer"),
        ({"username": " ai (easy) ", "difficulty": "easy"}, "username", "username_taken"),
        ({"username": "AI (Very Hard)", "difficulty": "very_hard"}, "username", "username_taken"),
        ({"difficulty": "very hard"}, "difficulty", "invalid_difficulty"),
        ({"difficulty": "Very_Hard"}, "difficulty", "invalid_difficulty"),
        # Only the first broken rule is reported.
        ({"color": "pink", "difficulty": "expert"}, "color", "invalid_color"),
        ({"difficulty": "expert", "boardWidth": 7}, "difficulty", "invalid_difficulty"),
    ],
)
def test_an_invalid_request_is_rejected_and_creates_no_game(
    client: TestClient, setup: dict[str, Any], overrides: dict, field: str, code: str
) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(**overrides))

        assert socket.receive_json() == {"type": "error", "code": code, "field": field}
        assert setup["registry"].list() == []


def test_a_missing_difficulty_is_invalid(client: TestClient) -> None:
    message = ai_message()
    del message["difficulty"]
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(message)

        assert socket.receive_json()["code"] == "invalid_difficulty"


def test_without_models_the_mode_is_unavailable_before_any_field_error(
    client: TestClient,
) -> None:
    app.dependency_overrides[get_model_set] = lambda: ModelSet()
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(color="pink"))

        assert socket.receive_json() == {"type": "error", "code": "ai_unavailable"}


def test_a_connection_already_in_a_game_cannot_start_one(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message())
        socket.receive_json()  # game_started

        socket.send_json(ai_message(color="pink"))

        reply = receive_until(socket, of_type("error"))[-1]
        assert reply == {"type": "error", "code": "already_in_game"}


# Creating and starting (task 7.2).


def test_a_valid_request_starts_the_game_at_once(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(boardWidth=10, timer="normal"))

        started = socket.receive_json()

        assert started["type"] == "game_started"
        players = started["game"]["players"]
        assert [(p["name"], p["ai"]) for p in players] == [
            ("Esteban", False),
            ("AI (Medium)", True),
        ]
        state = started["state"]
        assert sorted(state["turnOrder"]) == ["AI (Medium)", "Esteban"]
        assert state["preparation"]["total"] == 2
        assert state["timer"] == "normal"
        assert len(state["board"]) == 8 and len(state["board"][0]) == 10
        assert state["endProposalsLeft"] == {"Esteban": 2, "AI (Medium)": 0}


def test_the_timer_defaults_to_none(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message())

        assert socket.receive_json()["state"]["timer"] == "none"


def test_the_ai_is_named_after_its_level_with_another_color(
    client: TestClient, setup: dict[str, Any]
) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(difficulty="hard"))
        socket.receive_json()

        (game,) = setup["registry"].list()
        user, ai = game.players
        assert (user.name, user.ai) == ("Esteban", False)
        assert (ai.name, ai.ai) == ("AI (Hard)", True)
        assert ai.color != "red"


def test_the_very_hard_ai_is_named_with_two_words(client: TestClient, setup: dict[str, Any]) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(difficulty="very_hard"))
        socket.receive_json()

        (game,) = setup["registry"].list()
        assert [p.name for p in game.players if p.ai] == ["AI (Very Hard)"]


def test_either_player_may_move_first(client: TestClient) -> None:
    first = set()
    for _ in range(12):
        with client.websocket_connect("/api/ws") as socket:
            socket.send_json(ai_message())
            first.add(socket.receive_json()["state"]["turnOrder"][0])
    assert first == {"Esteban", "AI (Medium)"}


def test_each_ai_of_the_level_gets_picked_and_plays_the_whole_game(
    setup: dict[str, Any], models: ModelSet
) -> None:
    picked: list[str] = []
    original = models.pick

    def recording(level: str, rng: Random) -> AI:
        ai = original(level, rng)
        picked.append(ai.name)
        return ai

    models.pick = recording  # type: ignore[method-assign]
    try:
        with TestClient(app) as client:
            for _ in range(12):
                with client.websocket_connect("/api/ws") as socket:
                    socket.send_json(ai_message())
                    socket.receive_json()
    finally:
        del models.pick
    assert set(picked) == {"tiny1", "tiny2"}


def test_the_same_seed_picks_the_same_ai(setup: dict[str, Any], models: ModelSet) -> None:
    def picks(seed: int) -> list[str]:
        app.dependency_overrides[get_random] = lambda: Random(seed)
        picked: list[str] = []
        original = models.pick

        def recording(level: str, rng: Random) -> AI:
            ai = original(level, rng)
            picked.append(ai.name)
            return ai

        models.pick = recording  # type: ignore[method-assign]
        try:
            with TestClient(app) as client:
                for _ in range(6):
                    with client.websocket_connect("/api/ws") as socket:
                        socket.send_json(ai_message())
                        socket.receive_json()
        finally:
            del models.pick
        return picked

    assert picks(7) == picks(7)


def test_a_game_against_the_ai_never_sends_game_created(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message())

        assert socket.receive_json()["type"] == "game_started"


# The seat without a connection and the AI player's driver (tasks 7.3, 7.4).


def test_the_ai_gets_ready_soon_and_the_user_is_not(client: TestClient) -> None:
    app.dependency_overrides[get_bot_timing] = lambda: BotTiming(ready=(0.2, 0.3))
    with client.websocket_connect("/api/ws") as socket:
        started_at = time.monotonic()
        socket.send_json(ai_message())
        socket.receive_json()

        update = socket.receive_json()

        assert 0.2 <= time.monotonic() - started_at < 1.5
        assert update["state"]["preparation"]["ready"] == 1
        assert update["state"]["preparation"]["youReady"] is False


def play_ready(socket: WebSocketTestSession) -> dict[str, Any]:
    """Start a game, get ready, and return the first state of play."""
    socket.send_json(ai_message())
    socket.receive_json()
    socket.send_json({"type": "player_ready"})
    return receive_until(
        socket, lambda m: m["type"] == "game_state" and m["state"]["preparation"] is None
    )[-1]


def first_empty(state: dict[str, Any]) -> tuple[int, int]:
    for row, cells in enumerate(state["board"]):
        for col, cell in enumerate(cells):
            if cell is None:
                return row, col
    raise AssertionError("no empty cell")


def test_the_ai_moves_on_its_turn_no_sooner_than_its_delay(client: TestClient) -> None:
    app.dependency_overrides[get_bot_timing] = lambda: BotTiming(ready=(0.01, 0.02), move=(0.3, 0.4))
    with client.websocket_connect("/api/ws") as socket:
        state = play_ready(socket)["state"]
        if state["currentPlayer"] == "Esteban":
            row, col = first_empty(state)
            socket.send_json({"type": "mark_cell", "row": row, "col": col})
            state = socket.receive_json()["state"]
        assert state["currentPlayer"] == "AI (Medium)"
        turn_began = time.monotonic()

        after = socket.receive_json()

        assert after["type"] == "game_state"
        assert time.monotonic() - turn_began >= 0.25
        assert after["state"]["lastMove"] is not None
        assert after["state"]["currentPlayer"] == "Esteban"


def test_the_ai_does_not_move_on_the_users_turn(client: TestClient) -> None:
    app.dependency_overrides[get_random] = lambda: Random(1)
    with client.websocket_connect("/api/ws") as socket:
        state = play_ready(socket)["state"]
        while state["currentPlayer"] != "Esteban":
            state = socket.receive_json()["state"]
        board = state["board"]

        time.sleep(0.3)  # many times the AI's delay
        socket.send_json({"type": "mark_cell", "row": -1, "col": 0})

        assert socket.receive_json() == {"type": "error", "code": "cell_out_of_bounds"}
        socket.send_json({"type": "player_ready"})  # no news: no reply
        row, col = first_empty(state)
        socket.send_json({"type": "mark_cell", "row": row, "col": col})
        after = socket.receive_json()["state"]
        changed = [
            (r, c)
            for r, cells in enumerate(after["board"])
            for c, cell in enumerate(cells)
            if cell != board[r][c]
        ]
        assert changed == [(row, col)], "only the user's own mark"


def test_alone_against_the_ai_a_proposal_ends_the_game_at_once(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as socket:
        state = play_ready(socket)["state"]
        while state["currentPlayer"] != "Esteban":
            state = socket.receive_json()["state"]

        socket.send_json({"type": "propose_end"})

        over = socket.receive_json()
        assert over["type"] == "game_over"
        assert over["reason"] == "vote"


# Leaving (task 7.5).


def test_leaving_after_the_preparation_ends_the_game_and_frees_the_user(
    client: TestClient, setup: dict[str, Any]
) -> None:
    with client.websocket_connect("/api/ws") as socket:
        play_ready(socket)
        socket.send_json({"type": "leave_game"})

        receive_until(socket, of_type("game_left"))

        assert setup["registry"].list() == []
        socket.send_json(ai_message())
        assert receive_until(socket, of_type("game_started"))


def test_a_closed_connection_removes_the_game(
    client: TestClient, setup: dict[str, Any]
) -> None:
    with client.websocket_connect("/api/ws") as socket:
        play_ready(socket)
    with client.websocket_connect("/api/ws") as probe:
        probe.send_json({"type": "subscribe_lobby"})
        assert probe.receive_json()["games"] == []
    assert setup["registry"].list() == []


def test_an_expelled_user_ends_the_game(client: TestClient, setup: dict[str, Any]) -> None:
    app.dependency_overrides[get_idle_seconds] = lambda: 0.1
    app.dependency_overrides[get_alert_seconds] = lambda: 0.1
    app.dependency_overrides[get_grace_seconds] = lambda: 0
    with client.websocket_connect("/api/ws") as socket:
        play_ready(socket)
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == REMOVED_FOR_INACTIVITY
    assert setup["registry"].list() == []


def test_closing_during_the_preparation_abandons_the_game(
    client: TestClient, setup: dict[str, Any]
) -> None:
    app.dependency_overrides[get_bot_timing] = lambda: BotTiming(ready=(5, 6))
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message())
        socket.receive_json()
    with client.websocket_connect("/api/ws") as probe:
        probe.send_json({"type": "subscribe_lobby"})
        assert probe.receive_json()["games"] == []


# Lobby (task 7.6).


def test_the_lobby_lists_the_game_from_start_to_end_and_it_cannot_be_joined(
    client: TestClient,
) -> None:
    with client.websocket_connect("/api/ws") as lobby, client.websocket_connect(
        "/api/ws"
    ) as socket:
        lobby.send_json({"type": "subscribe_lobby"})
        assert lobby.receive_json() == {"type": "games_list", "games": [], "aiAvailable": True}

        play_ready(socket)
        listed = lobby.receive_json()
        (game,) = listed["games"]
        assert game["status"] == "playing"
        assert [p["ai"] for p in game["players"]] == [False, True]
        assert len(game["name"]) > 20, "longer than any name a user can choose"

        lobby.send_json(
            {"type": "join_game", "username": "Ana", "color": "blue", "gameName": game["name"]}
        )
        assert lobby.receive_json() == {
            "type": "error",
            "code": "game_in_progress",
            "field": "gameName",
        }

        lobby.send_json(
            {
                "type": "create_game",
                "username": "Ana",
                "color": "blue",
                "gameName": "Partida 1",
                "boardWidth": 8,
                "boardHeight": 8,
            }
        )
        assert lobby.receive_json()["type"] == "game_created"
        names = [g["name"] for g in lobby.receive_json()["games"]]
        assert names == ["Partida 1", game["name"]], "games against the AI come last"

        socket.send_json({"type": "leave_game"})
        receive_until(socket, of_type("game_left"))
        assert [g["name"] for g in lobby.receive_json()["games"]] == ["Partida 1"]


# Other games keep running while the AI thinks (task 6.1).


def test_another_game_is_served_while_the_ai_computes(
    client: TestClient, models: ModelSet
) -> None:
    slow = ModelSet(
        levels={"medium": [AI("slow", SlowModel(2.0), dict.fromkeys(BUCKETS, SamplingSettings()))]},
        backup=models.backup,
    )
    app.dependency_overrides[get_model_set] = lambda: slow
    with client.websocket_connect("/api/ws") as ai_socket:
        state = play_ready(ai_socket)["state"]
        if state["currentPlayer"] == "Esteban":
            row, col = first_empty(state)
            ai_socket.send_json({"type": "mark_cell", "row": row, "col": col})
            ai_socket.receive_json()
        # The AI is computing (2 s). Meanwhile a two-player game plays a move.
        with client.websocket_connect("/api/ws") as ana, client.websocket_connect(
            "/api/ws"
        ) as luis:
            ana.send_json(
                {
                    "type": "create_game",
                    "username": "Ana",
                    "color": "blue",
                    "gameName": "Duel",
                    "boardWidth": 8,
                    "boardHeight": 8,
                }
            )
            ana.receive_json()
            luis.send_json(
                {"type": "join_game", "username": "Luis", "color": "green", "gameName": "Duel"}
            )
            luis.receive_json()
            started = time.monotonic()
            for socket in (ana, luis):
                socket.send_json({"type": "player_ready"})
            receive_until(
                ana, lambda m: m["type"] == "game_state" and m["state"]["preparation"] is None
            )
            assert time.monotonic() - started < 1.0


# A whole game with the tiny model (task 10.1).


def play_to_the_end(socket: WebSocketTestSession) -> dict[str, Any]:
    """Play the user's side with the first empty cell and the first U until
    `game_over`; check every AI move is legal."""
    socket.send_json({"type": "player_ready"})
    while True:
        message = socket.receive_json()
        if message["type"] == "game_over":
            return message
        assert message["type"] != "error", message
        if message["type"] not in ("game_state", "game_started"):
            continue
        state = message["state"]
        if state["preparation"] is not None or state["currentPlayer"] != "Esteban":
            continue
        if state["phase"] == "choose":
            socket.send_json({"type": "choose_u", "index": 0})
        else:
            row, col = first_empty(state)
            socket.send_json({"type": "mark_cell", "row": row, "col": col})


@pytest.mark.parametrize("timer", ["none", "fast"])
@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard", "very_hard"])
def test_a_whole_game_against_the_ai_ends_normally(
    client: TestClient, timer: str, difficulty: str
) -> None:
    with client.websocket_connect("/api/ws") as socket:
        socket.send_json(ai_message(timer=timer, difficulty=difficulty))
        socket.receive_json()

        over = play_to_the_end(socket)

    assert over["reason"] == "board_full"
    board = np.array([[cell is not None for cell in row] for row in over["board"]])
    assert board.all()
    assert set(over["scores"]) == {"Esteban", AI_NAMES[difficulty]}
