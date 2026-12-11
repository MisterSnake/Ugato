import asyncio
from typing import Any

from app.games.lobby import (
    LobbyHub,
    game_summary,
    get_lobby_hub,
    is_against_ai,
    lobby_snapshot,
)
from app.games.match import Match
from app.games.models import Color, Game, Player, TimerMode
from app.games.registry import GameRegistry
from tests.games.randomness import FixedOrder


def make_game(name: str) -> Game:
    return Game(
        name=name,
        max_players=2,
        board_width=12,
        board_height=10,
        players=[Player(name="Esteban", color=Color.RED)],
    )


def summary(name: str) -> dict[str, object]:
    return {
        "name": name,
        "status": "waiting",
        "maxPlayers": 2,
        "boardWidth": 12,
        "boardHeight": 10,
        "timer": "none",
        "players": [{"name": "Esteban", "color": "red", "ai": False}],
    }


def test_snapshot_of_an_empty_registry() -> None:
    assert lobby_snapshot(GameRegistry()) == {
        "type": "games_list",
        "games": [],
        "aiAvailable": False,
    }


def test_snapshot_lists_the_newest_game_first() -> None:
    registry = GameRegistry()
    registry.add(make_game("Partida 1"))
    registry.add(make_game("Duel"))

    assert lobby_snapshot(registry) == {
        "type": "games_list",
        "games": [summary("Duel"), summary("Partida 1")],
        "aiAvailable": False,
    }


class FakeSocket:
    def __init__(self) -> None:
        self.sent: list[Any] = []

    async def send_json(self, message: Any) -> None:
        self.sent.append(message)


MESSAGE = {"type": "games_list", "games": []}


def test_broadcast_reaches_every_subscriber_once() -> None:
    hub = LobbyHub()
    first, second = FakeSocket(), FakeSocket()
    hub.subscribe(first)
    hub.subscribe(second)

    asyncio.run(hub.broadcast(MESSAGE))

    assert first.sent == [MESSAGE]
    assert second.sent == [MESSAGE]


def test_subscribing_twice_still_delivers_once() -> None:
    hub = LobbyHub()
    socket = FakeSocket()
    hub.subscribe(socket)
    hub.subscribe(socket)

    asyncio.run(hub.broadcast(MESSAGE))

    assert socket.sent == [MESSAGE]


def test_unsubscribed_socket_receives_nothing() -> None:
    hub = LobbyHub()
    socket = FakeSocket()
    hub.subscribe(socket)
    hub.unsubscribe(socket)

    asyncio.run(hub.broadcast(MESSAGE))

    assert socket.sent == []


def test_get_lobby_hub_returns_one_shared_hub() -> None:
    assert get_lobby_hub() is get_lobby_hub()


class BrokenSocket:
    def __init__(self) -> None:
        self.attempts = 0

    async def send_json(self, message: Any) -> None:
        self.attempts += 1
        raise RuntimeError("connection is gone")


def test_failed_subscriber_does_not_block_the_others_and_is_dropped() -> None:
    hub = LobbyHub()
    first, broken, last = FakeSocket(), BrokenSocket(), FakeSocket()
    for socket in (first, broken, last):
        hub.subscribe(socket)

    asyncio.run(hub.broadcast(MESSAGE))
    asyncio.run(hub.broadcast(MESSAGE))

    assert first.sent == [MESSAGE, MESSAGE]
    assert last.sent == [MESSAGE, MESSAGE]
    assert broken.attempts == 1


def test_a_game_that_has_not_started_is_waiting() -> None:
    assert game_summary(make_game("Partida 1"))["status"] == "waiting"


def start(game: Game) -> None:
    game.players.append(Player(name="Ana", color=Color.BLUE))
    names = [player.name for player in game.players]
    game.match = Match(
        names, game.board_width, game.board_height, FixedOrder(*reversed(names))
    )


def test_a_started_game_lists_only_the_players_still_in_it() -> None:
    game = make_game("Partida 1")
    game.players.append(Player(name="Luis", color=Color.GREEN))
    start(game)

    game.match.leave("Esteban")

    summary_ = game_summary(game)
    assert summary_["status"] == "playing"
    # In join order, whatever the turn order is.
    assert summary_["players"] == [
        {"name": "Luis", "color": "green", "ai": False},
        {"name": "Ana", "color": "blue", "ai": False},
    ]


def test_the_summary_has_the_timer_mode_of_the_game() -> None:
    game = make_game("Partida 1")
    game.timer = TimerMode.NORMAL

    assert game_summary(game)["timer"] == "normal"


def listed_order(registry: GameRegistry) -> list[str]:
    return [game["name"] for game in lobby_snapshot(registry)["games"]]


def two_games() -> tuple[GameRegistry, Game, Game]:
    """A registry where "Partida 1" was created before "Duel"."""
    registry = GameRegistry()
    older, newer = make_game("Partida 1"), make_game("Duel")
    registry.add(older)
    registry.add(newer)
    return registry, older, newer


def test_waiting_games_are_ordered_by_creation() -> None:
    registry, _, _ = two_games()

    assert listed_order(registry) == ["Duel", "Partida 1"]


def test_games_in_progress_are_listed_last() -> None:
    registry, _, newer = two_games()

    start(newer)

    assert listed_order(registry) == ["Partida 1", "Duel"]


def test_games_in_progress_are_listed_newest_first() -> None:
    registry, older, newer = two_games()

    start(older)
    start(newer)

    assert listed_order(registry) == ["Duel", "Partida 1"]


def test_the_snapshot_says_whether_games_against_the_ai_are_available() -> None:
    assert lobby_snapshot(GameRegistry(), ai_available=True)["aiAvailable"] is True


def ai_game(name: str, *ais: str, users: tuple[str, ...] = ("Esteban",)) -> Game:
    players = [Player(name=user, color=Color.RED) for user in users]
    players += [Player(name=ai, color=Color.BLUE, ai=True) for ai in ais]
    game = Game(name=name, max_players=len(players), board_width=10, board_height=8, players=players)
    names = [player.name for player in players]
    game.match = Match(names, 10, 8, FixedOrder(*names), ai_players=ais)
    return game


def test_the_summary_says_which_players_are_ai_players() -> None:
    assert game_summary(ai_game("x", "AI (Hard)"))["players"] == [
        {"name": "Esteban", "color": "red", "ai": False},
        {"name": "AI (Hard)", "color": "blue", "ai": True},
    ]


def test_one_user_and_one_or_more_ais_is_a_game_against_the_ai() -> None:
    assert is_against_ai(ai_game("x", "AI (Medium)"))
    assert is_against_ai(ai_game("x", "AI 1", "AI 2"))
    assert not is_against_ai(ai_game("x", "AI (Medium)", users=("Esteban", "Ana")))
    assert not is_against_ai(make_game("Partida 1"))


def test_games_against_the_ai_come_last_and_newest_first() -> None:
    registry = GameRegistry()
    registry.add(ai_game("ai-old", "AI (Easy)"))
    registry.add(make_game("Partida 1"))
    duel = make_game("Duel")
    registry.add(duel)
    start(duel)
    registry.add(ai_game("ai-new", "AI (Hard)"))

    assert listed_order(registry) == ["Partida 1", "Duel", "ai-new", "ai-old"]
