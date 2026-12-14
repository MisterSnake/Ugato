"""Generate the Elo ladder from checkpoints.

Every checkpoint plays with every sampling setting of a grid, as production
would play it, and a round robin between all of them and the random player
rates each (checkpoint, setting) pair per board-size bucket. The report goes to
`<output>/ladder_report.json`; level selection reads it.
"""

import argparse
import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch

from ugato_training.elo import ANCHOR, BUCKETS
from ugato_training.gate import Player
from ugato_training.keep_awake import keep_awake
from ugato_training.ladder import LadderConfig, ModelPlayer, RandomPlayer, run_ladder, write_report
from ugato_training.network import Network
from ugato_training.sampling import SamplingSettings

REPORT = "ladder_report.json"

# From the strongest to the weakest, as the preview levels (Hard, Medium, Easy).
DEFAULT_GRID = (
    SamplingSettings(opening_moves=1, band=0.95, temperature=0.0),
    SamplingSettings(opening_moves=2, band=0.5, temperature=0.5),
    SamplingSettings(opening_moves=4, band=0.0, temperature=1.0),
)


@dataclass
class Checkpoint:
    name: str  # file stem
    iteration: int
    stage: int
    final_stage: bool
    network: Network


def player_name(checkpoint: str, setting: int) -> str:
    return f"{checkpoint}@{setting}"


def load_checkpoints(paths: list[Path]) -> dict[str, Checkpoint]:
    """The checkpoints by file stem, as saved by `Run.save`."""
    loaded: dict[str, Checkpoint] = {}
    for path in paths:
        name = Path(path).stem
        if name in loaded:
            raise ValueError(f"two checkpoints are named {name}: file stems must be unique")
        state = torch.load(path, map_location="cpu", weights_only=False)
        network = Network(state["network_config"])
        network.load_state_dict(state["network"])
        loaded[name] = Checkpoint(
            name,
            state["iteration"],
            state["stage"],
            state["final_stage"],
            network.eval(),
        )
    return loaded


def build_players(
    checkpoints: dict[str, Checkpoint],
    grid: tuple[SamplingSettings, ...],
    generator: torch.Generator,
) -> dict[str, Player]:
    """The random anchor, then one player per checkpoint and setting."""
    players: dict[str, Player] = {ANCHOR: RandomPlayer(generator)}
    for checkpoint in checkpoints.values():
        for index, settings in enumerate(grid):
            players[player_name(checkpoint.name, index)] = ModelPlayer(
                checkpoint.network.evaluate, dict.fromkeys(BUCKETS, settings), generator
            )
    return players


def sparse_pairs(
    checkpoints: list[str], settings: int, offsets: tuple[int, ...]
) -> list[tuple[str, str]]:
    """Who plays whom when a full round robin is too slow. `checkpoints` are
    in training order. Players of similar strength carry the information, so:
    the random anchor plays the first checkpoint, every checkpoint plays its own
    other settings, and each setting plays the same setting of the checkpoints
    `offsets` places later."""
    pairs: list[tuple[str, str]] = []
    pairs += [(ANCHOR, player_name(checkpoints[0], s)) for s in range(settings)]
    for index, name in enumerate(checkpoints):
        pairs += [
            (player_name(name, s), player_name(name, t))
            for s in range(settings)
            for t in range(s + 1, settings)
        ]
        for offset in offsets:
            if index + offset < len(checkpoints):
                later = checkpoints[index + offset]
                pairs += [(player_name(name, s), player_name(later, s)) for s in range(settings)]
    return list(dict.fromkeys(pairs))


def generate_ladder(
    paths: list[Path],
    grid: tuple[SamplingSettings, ...],
    config: LadderConfig,
    seed: int,
    progress: Any = None,
) -> dict[str, Any]:
    """Run the round robin and describe every player in the report."""
    checkpoints = load_checkpoints(paths)
    players = build_players(checkpoints, grid, torch.Generator().manual_seed(seed))
    pairs = None
    if config.pair_offsets is not None:
        order = sorted(checkpoints.values(), key=lambda c: (c.iteration, c.name))
        pairs = sparse_pairs([c.name for c in order], len(grid), config.pair_offsets)
    report = run_ladder(players, config, progress, pairs)
    report["settings"] = [dataclasses.asdict(settings) for settings in grid]
    report["entries"] = {
        player_name(c.name, index): {
            "checkpoint": c.name,
            "setting": index,
            "iteration": c.iteration,
            "stage": c.stage,
            "final_stage": c.final_stage,
        }
        for c in checkpoints.values()
        for index in range(len(grid))
    }
    return report


def _ladder_settings(path: Path | None) -> tuple[LadderConfig, tuple[SamplingSettings, ...]]:
    """`games_per_pair`, `bucket_sizes` and `grid` from a JSON file, else defaults."""
    data = json.loads(path.read_text(encoding="utf-8-sig")) if path else {}
    changes: dict[str, Any] = {}
    if "games_per_pair" in data:
        changes["games_per_pair"] = data["games_per_pair"]
    if "pair_offsets" in data:
        changes["pair_offsets"] = tuple(data["pair_offsets"])
    if "bucket_sizes" in data:
        changes["bucket_sizes"] = {
            bucket: tuple((h, w) for h, w in sizes) for bucket, sizes in data["bucket_sizes"].items()
        }
    grid = tuple(SamplingSettings(**item) for item in data["grid"]) if "grid" in data else DEFAULT_GRID
    return LadderConfig(**changes), grid


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--checkpoints", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True, help="folder of the report")
    parser.add_argument(
        "--config", type=Path, help="JSON with games_per_pair, pair_offsets, bucket_sizes and grid"
    )
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    config, grid = _ladder_settings(args.config)

    def progress(first: str, second: str, bucket: str, seconds: float) -> None:
        print(f"{first} vs {second}, {bucket}: {seconds:.1f}s", flush=True)

    with keep_awake():
        report = generate_ladder(args.checkpoints, grid, config, args.seed, progress)
    args.output.mkdir(parents=True, exist_ok=True)
    write_report(report, args.output / REPORT)
    print(f"wrote {args.output / REPORT}: {report['games']} games", flush=True)


if __name__ == "__main__":
    main()
