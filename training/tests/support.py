"""Paths, loaders and builders shared by the tests."""

import json
from pathlib import Path
from typing import Any

import torch

from ugato_training.engine import EMPTY, Games

TRAINING_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = TRAINING_ROOT.parent
FIXTURES = Path(__file__).parent / "fixtures"

RULE_CASES = FIXTURES / "rule_cases"
ENCODING = FIXTURES / "encoding"
SAMPLING = FIXTURES / "sampling"
BACKEND_RULE_CASES = REPO_ROOT / "backend" / "tests" / "games" / "rule_cases"


def folder_bytes(folder: Path) -> dict[str, bytes]:
    """Every file of a folder by name, as raw bytes."""
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


def load_json_folder(folder: Path) -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.json"))
    ]


def load_rule_cases() -> list[dict[str, Any]]:
    return load_json_folder(RULE_CASES)


def rule_case(name: str) -> dict[str, Any]:
    return json.loads((RULE_CASES / f"{name}.json").read_text(encoding="utf-8"))


def parse_grid(
    rows: list[str], players: list[str]
) -> tuple[torch.Tensor, torch.Tensor]:
    """The owner (seat in `players`, or EMPTY) and disabled flags of each cell."""
    seats = {name: seat for seat, name in enumerate(players)}
    owner = torch.tensor(
        [[EMPTY if char == "." else seats[char.upper()] for char in row] for row in rows],
        dtype=torch.int8,
    )
    disabled = torch.tensor([[char.islower() for char in row] for row in rows])
    return owner, disabled


def games_from_case(case: dict[str, Any]) -> Games:
    """A batch of one game in the case's position, its first player to move."""
    players = case["players"]
    owner, disabled = parse_grid(case["board"], players)
    scores = torch.tensor([case["scores"][name] for name in players])
    return Games.from_position(owner, disabled, scores, current=0)


def observe(games: Games, index: int, players: list[str]) -> dict[str, Any]:
    """The facts a rule case can expect about one game, in its notation."""
    observed: dict[str, Any] = {
        "board": board_grid(games, index, players),
        "phase": "choose" if bool(games.choosing[index]) else "mark",
        "candidates": games.pending_candidates()[index],
        "scores": {
            name: int(games.scores[index, seat]) for seat, name in enumerate(players)
        },
        "gameOver": bool(games.done[index]),
    }
    if games.done[index]:
        winners = games.winners()[index]
        observed["winners"] = sorted(
            name for seat, name in enumerate(players) if winners[seat]
        )
    else:
        observed["currentPlayer"] = players[int(games.current[index])]
    return observed


def play(games: Games, action: dict[str, Any]) -> None:
    """Play one rule case action in every game of the batch."""
    if "mark" in action:
        games.mark(games.cell_index(*action["mark"]))
    else:
        games.choose(action["choose"])


def board_grid(games: Games, index: int, players: list[str]) -> list[str]:
    """One game's board in the rule cases' notation."""
    height, width = games.board_size(index)
    rows = []
    for row in range(height):
        chars = []
        for col in range(width):
            seat = int(games.owner[index, row, col])
            if seat == EMPTY:
                chars.append(".")
            elif games.disabled[index, row, col]:
                chars.append(players[seat].lower())
            else:
                chars.append(players[seat])
        rows.append("".join(chars))
    return rows
