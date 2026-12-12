from typing import Any

from fastapi import WebSocket

from app.games.fanout import send_to_each
from app.games.models import Game, GameStatus, Player
from app.games.registry import GameRegistry


def game_summary(game: Game) -> dict[str, Any]:
    return {
        "name": game.name,
        "maxPlayers": game.max_players,
        "boardWidth": game.board_width,
        "boardHeight": game.board_height,
        "timer": game.timer,
        "status": game.status,
        "players": [
            {"name": player.name, "color": player.color, "ai": player.ai}
            for player in _players_in(game)
        ],
    }


def _players_in(game: Game) -> list[Player]:
    """The players of a game, without those who left a started one."""
    return [
        player
        for player in game.players
        if game.match is None or player.name not in game.match.left
    ]


def is_against_ai(game: Game) -> bool:
    """Whether the players still in the game are one user and one or more AI
    players. The client applies the same rule to its rows."""
    players = _players_in(game)
    users = sum(not player.ai for player in players)
    return users == 1 and len(players) > 1


def lobby_snapshot(registry: GameRegistry, ai_available: bool = False) -> dict[str, Any]:
    """The `games_list` message: waiting games first, then the ones in
    progress, then the games against the AI, whatever their status.

    Each group goes from newest to oldest.
    """
    # The sort is stable, so each group keeps the newest-first order.
    games = sorted(reversed(registry.list()), key=_group)
    return {
        "type": "games_list",
        "games": [game_summary(game) for game in games],
        "aiAvailable": ai_available,
    }


def _group(game: Game) -> int:
    if is_against_ai(game):
        return 2
    return 1 if game.status is GameStatus.PLAYING else 0


class LobbyHub:
    """The connections that receive lobby updates."""

    def __init__(self) -> None:
        self._subscribers: set[WebSocket] = set()

    def subscribe(self, websocket: WebSocket) -> None:
        self._subscribers.add(websocket)

    def unsubscribe(self, websocket: WebSocket) -> None:
        self._subscribers.discard(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        for websocket in await send_to_each(self._subscribers, message):
            self.unsubscribe(websocket)


_hub = LobbyHub()


def get_lobby_hub() -> LobbyHub:
    return _hub
