"""Games of different board sizes share one padded batch."""

import random

import pytest
import torch

from ugato_training.engine import Games

DEVICES = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
SIZES = [(8, 8), (10, 12)]  # (height, width)


def snapshot(games: Games, index: int) -> dict:
    """One game's state cropped to its real board."""
    height, width = games.board_size(index)
    legal = games.legal_marks().view(games.batch_size, *games.owner.shape[1:])
    return {
        "owner": games.owner[index, :height, :width].cpu().tolist(),
        "disabled": games.disabled[index, :height, :width].cpu().tolist(),
        "legal": legal[index, :height, :width].cpu().tolist(),
        "scores": games.scores[index].cpu().tolist(),
        "current": int(games.current[index]),
        "choosing": bool(games.choosing[index]),
        "done": bool(games.done[index]),
    }


@pytest.mark.parametrize("device", DEVICES)
def test_new_games_are_empty_and_padded(device: str) -> None:
    games = Games.new(SIZES, num_players=2, device=device)

    assert games.owner.shape == (2, 10, 12)
    assert games.board_size(0) == (8, 8)
    assert games.board_size(1) == (10, 12)
    assert games.legal_marks().sum(dim=1).tolist() == [64, 120]
    assert not games.done.any()


@pytest.mark.parametrize("device", DEVICES)
def test_a_mixed_batch_plays_like_each_game_alone(device: str) -> None:
    rng = random.Random(7)
    batch = Games.new(SIZES, num_players=2, device=device)
    alone = [Games.new([size], num_players=2, device=device) for size in SIZES]

    while not batch.done.all():
        marks = torch.zeros(2, dtype=torch.int64)
        choices = torch.zeros(2, dtype=torch.int64)
        marking = torch.zeros(2, dtype=torch.bool)
        choosing = torch.zeros(2, dtype=torch.bool)
        for index, game in enumerate(alone):
            if game.done[0]:
                continue
            if game.choosing[0]:
                choice = rng.randrange(int(game.pending[0].sum()))
                game.choose(choice)
                choices[index], choosing[index] = choice, True
            else:
                legal = game.legal_marks()[0].nonzero().flatten().tolist()
                cell = rng.choice(legal)
                game.mark(cell)
                row, col = divmod(cell, game.width)
                marks[index], marking[index] = batch.cell_index(row, col), True
        batch.mark(marks.to(device), active=marking.to(device))
        batch.choose(choices.to(device), active=choosing.to(device))

        for index, game in enumerate(alone):
            assert snapshot(batch, index) == snapshot(game, 0)

    assert all(game.done[0] for game in alone)
    assert batch.scores.sum() > 0, "the games should have scored some Us"


def test_select_and_cat_keep_every_game_intact() -> None:
    """The 8x8 game is left in a choose phase, so its pending cell must move
    between its padded width (12) and its real width (8)."""
    rng = random.Random(3)
    games = Games.new(SIZES, num_players=2)
    small, large = torch.tensor([True, False]), torch.tensor([False, True])
    while not games.choosing[0]:
        if games.done[0]:
            games = Games.new(SIZES, num_players=2)
        legal = games.legal_marks()[0].nonzero().flatten().tolist()
        games.mark(rng.choice(legal), active=small)
    for _ in range(10):
        legal = games.legal_marks()[1].nonzero().flatten().tolist()
        games.mark(rng.choice(legal), active=large)
        games.choose(0, active=large)

    parts = [games.select(index) for index in range(2)]
    assert parts[0].owner.shape == (1, 8, 8)
    joined = Games.cat(parts[::-1])

    for index in range(2):
        assert snapshot(parts[index], 0) == snapshot(games, index)
        assert snapshot(joined, 1 - index) == snapshot(games, index)
        assert parts[index].pending_candidates() == games.pending_candidates()[index:index + 1]
