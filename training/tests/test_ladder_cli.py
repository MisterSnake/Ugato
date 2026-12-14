"""The ladder entry point: players from checkpoints and sampling settings, and its report."""

import json
from pathlib import Path

import pytest
import torch

from ugato_training.elo import ANCHOR
from ugato_training.ladder import LadderConfig, ModelPlayer, RandomPlayer
from ugato_training.ladder_cli import (
    DEFAULT_GRID,
    build_players,
    generate_ladder,
    load_checkpoints,
    main,
    player_name,
)
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings

TINY_SIZES = {"small": ((8, 8),), "medium": ((13, 13),), "large": ((21, 21),)}
GRID = (SamplingSettings(band=0.95), SamplingSettings(opening_moves=4, band=0.0, temperature=1.0))


def save_checkpoint(path: Path, seed: int, iteration: int, stage: int, final: bool) -> Path:
    torch.manual_seed(seed)
    net = Network(NetworkConfig(blocks=1, channels=8, head_hidden=8))
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "iteration": iteration,
            "stage": stage,
            "final_stage": final,
            "network_config": net.config,
            "network": net.state_dict(),
        },
        path,
    )
    return path


@pytest.fixture
def paths(tmp_path: Path) -> list[Path]:
    return [
        save_checkpoint(tmp_path / "ckpt_00010.pt", 1, 10, 0, False),
        save_checkpoint(tmp_path / "ckpt_00020.pt", 2, 20, 1, True),
    ]


def test_checkpoints_are_loaded_by_file_stem_with_their_stage(paths: list[Path]) -> None:
    loaded = load_checkpoints(paths)

    assert list(loaded) == ["ckpt_00010", "ckpt_00020"]
    assert (loaded["ckpt_00010"].iteration, loaded["ckpt_00010"].stage) == (10, 0)
    assert (loaded["ckpt_00010"].final_stage, loaded["ckpt_00020"].final_stage) == (False, True)
    assert not loaded["ckpt_00010"].network.training


def test_a_checkpoint_stem_used_twice_is_refused(tmp_path: Path) -> None:
    first = save_checkpoint(tmp_path / "a" / "ckpt_00010.pt", 1, 10, 0, False)
    second = save_checkpoint(tmp_path / "b" / "ckpt_00010.pt", 2, 10, 0, False)

    with pytest.raises(ValueError, match="ckpt_00010"):
        load_checkpoints([first, second])


def test_there_is_one_player_per_checkpoint_and_setting_and_the_anchor(paths: list[Path]) -> None:
    players = build_players(load_checkpoints(paths), GRID, torch.Generator().manual_seed(0))

    assert list(players) == [
        ANCHOR,
        player_name("ckpt_00010", 0),
        player_name("ckpt_00010", 1),
        player_name("ckpt_00020", 0),
        player_name("ckpt_00020", 1),
    ]
    assert isinstance(players[ANCHOR], RandomPlayer)
    for name, player in players.items():
        if name != ANCHOR:
            assert isinstance(player, ModelPlayer)


def test_a_player_uses_its_setting_on_every_bucket(paths: list[Path]) -> None:
    players = build_players(load_checkpoints(paths), GRID, torch.Generator().manual_seed(0))

    player = players[player_name("ckpt_00020", 1)]

    assert isinstance(player, ModelPlayer)
    assert player.settings == {bucket: GRID[1] for bucket in ("small", "medium", "large")}


def test_the_ladder_rates_every_checkpoint_with_every_setting(paths: list[Path]) -> None:
    # Two checkpoints with one setting: 3 players, so the large boards stay cheap.
    report = generate_ladder(
        paths, GRID[:1], LadderConfig(games_per_pair=2, bucket_sizes=TINY_SIZES), seed=0
    )

    names = [player_name(c, 0) for c in ("ckpt_00010", "ckpt_00020")]
    assert report["players"] == [ANCHOR, *names]
    assert report["games"] == 3 * 3 * 2  # pairs x buckets x games per pair
    for bucket, rated in report["ratings"].items():
        assert set(rated) == {ANCHOR, *names}, bucket
        assert rated[ANCHOR] == 0


def test_the_report_says_what_each_player_is(paths: list[Path]) -> None:
    report = generate_ladder(
        paths[1:], GRID, LadderConfig(games_per_pair=2, bucket_sizes=TINY_SIZES), seed=0
    )

    assert report["settings"] == [
        {"opening_moves": 0, "opening_temperature": 1.0, "band": 0.95, "temperature": 0.0},
        {"opening_moves": 4, "opening_temperature": 1.0, "band": 0.0, "temperature": 1.0},
    ]
    assert report["entries"][player_name("ckpt_00020", 1)] == {
        "checkpoint": "ckpt_00020",
        "setting": 1,
        "iteration": 20,
        "stage": 1,
        "final_stage": True,
    }
    assert ANCHOR not in report["entries"]


def test_the_same_seed_gives_the_same_report(paths: list[Path]) -> None:
    config = LadderConfig(games_per_pair=2, bucket_sizes=TINY_SIZES)

    first = generate_ladder(paths, GRID[:1], config, seed=3)
    second = generate_ladder(paths, GRID[:1], config, seed=3)

    assert first == second


def test_progress_is_reported_for_every_pair_and_bucket(paths: list[Path]) -> None:
    seen = []

    generate_ladder(
        paths,
        GRID[:1],
        LadderConfig(games_per_pair=2, bucket_sizes=TINY_SIZES),
        seed=0,
        progress=lambda first, second, bucket, seconds: seen.append((first, second, bucket)),
    )

    assert len(seen) == 3 * 3
    assert len(set(seen)) == len(seen)


def test_the_default_grid_starts_with_the_strongest_setting() -> None:
    assert DEFAULT_GRID[0].band >= max(s.band for s in DEFAULT_GRID)
    assert DEFAULT_GRID[0].opening_moves <= min(s.opening_moves for s in DEFAULT_GRID)


def test_main_writes_the_report_to_the_output_folder(tmp_path: Path, paths: list[Path]) -> None:
    config = tmp_path / "ladder.json"
    config.write_text(
        json.dumps(
            {
                "games_per_pair": 2,
                "bucket_sizes": {b: [list(s) for s in sizes] for b, sizes in TINY_SIZES.items()},
                "grid": [{"band": 0.95}],
            }
        ),
        encoding="utf-8-sig",
    )
    output = tmp_path / "out"

    main(["--checkpoints", *map(str, paths), "--output", str(output), "--config", str(config)])

    report = json.loads((output / "ladder_report.json").read_text(encoding="utf-8"))
    assert report["players"][0] == ANCHOR
    assert len(report["players"]) == 3
    assert set(report["ratings"]) == {"small", "medium", "large"}


# --- sparse pairing ---------------------------------------------------------

from ugato_training.ladder import run_ladder  # noqa: E402
from ugato_training.ladder_cli import sparse_pairs  # noqa: E402

CHAIN = [f"c{i}" for i in range(4)]


def test_sparse_pairs_link_neighbours_settings_and_the_anchor() -> None:
    pairs = sparse_pairs(CHAIN, settings=2, offsets=(1,))

    names = lambda c, s: player_name(c, s)  # noqa: E731
    assert set(pairs) == {
        (ANCHOR, names("c0", 0)),
        (ANCHOR, names("c0", 1)),
        *((names(c, 0), names(c, 1)) for c in CHAIN),
        *((names(a, s), names(b, s)) for a, b in zip(CHAIN, CHAIN[1:]) for s in (0, 1)),
    }
    assert len(pairs) == len(set(pairs)), "no pair twice"


def test_sparse_pairs_with_more_offsets_reach_further_but_never_repeat() -> None:
    pairs = sparse_pairs(CHAIN, settings=1, offsets=(1, 2))

    assert (player_name("c0", 0), player_name("c2", 0)) in pairs
    assert (player_name("c0", 0), player_name("c3", 0)) not in pairs
    assert len(pairs) == len(set(pairs))


def test_sparse_pairs_connect_every_player_to_the_anchor() -> None:
    chain = [f"c{i}" for i in range(12)]
    pairs = sparse_pairs(chain, settings=3, offsets=(1, 2))
    everyone = {ANCHOR} | {player_name(c, s) for c in chain for s in range(3)}

    reached, frontier = {ANCHOR}, [ANCHOR]
    while frontier:
        node = frontier.pop()
        for a, b in pairs:
            for here, there in ((a, b), (b, a)):
                if here == node and there not in reached:
                    reached.add(there)
                    frontier.append(there)

    assert reached == everyone


def test_the_runner_plays_only_the_pairs_it_is_given() -> None:
    from ugato_training.ladder import RandomPlayer

    generator = torch.Generator().manual_seed(0)
    players = {name: RandomPlayer(generator) for name in ("random", "a", "b", "c")}
    config = LadderConfig(games_per_pair=2, bucket_sizes={"small": ((8, 8),)})

    report = run_ladder(players, config, pairs=[("random", "a"), ("a", "b")])

    assert report["games"] == 2 * 2


def test_a_long_chain_of_close_players_recovers_their_ratings() -> None:
    """24 players 100 Elo apart, each playing only its neighbours: the solver
    must run until it settles, and the prior must not drag the end of the chain."""
    from ugato_training.elo import GameResult, ratings

    generator = torch.Generator().manual_seed(1)
    true = {f"p{i}": 100.0 * i for i in range(24)}
    true[ANCHOR] = 0.0
    chain = [ANCHOR, *true_names(true)]
    games = []
    for a, b in zip(chain, chain[1:]):
        win = 1 / (1 + 10 ** ((true[a] - true[b]) / 400))  # b beats a
        for _ in range(600):
            score = 0.0 if float(torch.rand(1, generator=generator)) < win else 1.0
            games.append(GameResult(a, b, score, (8, 8)))

    rated = ratings(games)

    for name, rating in true.items():
        assert rated[name] == pytest.approx(rating, abs=170), name


def true_names(true: dict[str, float]) -> list[str]:
    return [name for name in true if name != ANCHOR]
