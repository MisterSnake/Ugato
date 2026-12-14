"""Choose the AIs of each difficulty level from a ladder report.

Reads `ladder_report.json` (from `ladder_cli`), picks the checkpoints and
sampling settings that land inside each level's Elo range, and writes the
level table `levels.json` that the backend reads. It prints which checkpoints
to export, and under which names.

    python -m ugato_training.levels_cli --report runs/ladder/ladder_report.json \\
        --run v5 --output runs/ladder
"""

import argparse
import json
from pathlib import Path
from typing import Any

import torch

from ugato_training.elo import BUCKETS
from ugato_training.export import ModelInfo, _git_commit, export_model
from ugato_training.ladder_cli import player_name
from ugato_training.levels import (
    LEVELS,
    Candidate,
    LevelConfig,
    LevelTable,
    Rate,
    select_levels,
    write_level_table,
)
from ugato_training.network import Network
from ugato_training.sampling import SamplingSettings


def _grid(report: dict[str, Any]) -> tuple[SamplingSettings, ...]:
    return tuple(SamplingSettings(**item) for item in report["settings"])


def candidates_from_report(report: dict[str, Any], run: str, preview: bool) -> list[Candidate]:
    """One candidate per rated checkpoint, in training order. Its model file is
    `<run>_<checkpoint>`. `preview` treats every checkpoint as final-stage:
    only for a preview set, never for the levels that ship."""
    seen: dict[str, dict[str, Any]] = {}
    for entry in report["entries"].values():
        seen.setdefault(entry["checkpoint"], entry)
    ordered = sorted(seen.values(), key=lambda entry: (entry["iteration"], entry["checkpoint"]))
    return [
        Candidate(
            name=entry["checkpoint"],
            model=f"{run}_{entry['checkpoint']}",
            run=run,
            iteration=entry["iteration"],
            final_stage=preview or entry["final_stage"],
        )
        for entry in ordered
    ]


def rate_from_report(report: dict[str, Any]) -> Rate:
    """The Elo of a checkpoint playing with a setting of the report's grid."""
    grid = _grid(report)

    def rate(candidate: Candidate, settings: SamplingSettings, bucket: str) -> float:
        return report["ratings"][bucket][player_name(candidate.name, grid.index(settings))]

    return rate


def select_from_report(
    report: dict[str, Any],
    run: str,
    preview: bool,
    gap: float = 200.0,
    margin: float = 60.0,
    max_ais: int = 3,
    relative: bool = False,
    min_band: float = 0.0,
) -> tuple[LevelTable, LevelConfig]:
    """`min_band` keeps out every sampling setting that may play a move less
    likely than `min_band` times the best move's: noise stays among the
    network's best options. The first setting left is the strongest."""
    grid = tuple(setting for setting in _grid(report) if setting.band >= min_band)
    if not grid:
        raise ValueError(f"no sampling setting of the report has a band of at least {min_band}")
    config = LevelConfig(
        gap=gap, margin=margin, max_ais=max_ais, settings_grid=grid, relative=relative
    )
    table = select_levels(candidates_from_report(report, run, preview), rate_from_report(report), config)
    return table, config


def export_table(
    table: LevelTable,
    report: dict[str, Any],
    run: str,
    checkpoints: Path,
    output: Path,
) -> list[str]:
    """Export every model of the table and the backup to ONNX with its manifest
    and README, into `output`. The Elo of each is the one the ladder measured
    with the settings it plays with (the strongest setting, for the backup).
    Returns the model names."""
    grid = _grid(report)
    candidates = {c.model: c for c in candidates_from_report(report, run, preview=True)}
    elo: dict[str, dict[str, float]] = {}
    for level in table.levels.values():
        for ai in level:
            elo.setdefault(ai.model, ai.elo)
    if table.backup not in elo:
        backup = candidates[table.backup]
        elo[table.backup] = {b: rate_from_report(report)(backup, grid[0], b) for b in BUCKETS}
    commit = _git_commit()
    for model, ratings in elo.items():
        candidate = candidates[model]
        saved = torch.load(checkpoints / f"{candidate.name}.pt", map_location="cpu", weights_only=False)
        network = Network(saved["network_config"])
        network.load_state_dict(saved["network"])
        export_model(network, output, model, ModelInfo(candidate.name, commit, dict(ratings)))
    return list(elo)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, required=True, help="ladder_report.json")
    parser.add_argument("--run", required=True, help="name of the run: prefix of the model files")
    parser.add_argument("--output", type=Path, required=True, help="folder of levels.json")
    parser.add_argument("--gap", type=float, default=200.0, help="Elo between levels")
    parser.add_argument("--margin", type=float, default=60.0, help="half the width of a level's range")
    parser.add_argument(
        "--relative",
        action="store_true",
        help="gap and margin are fractions of each bucket's best rating, e.g. --gap 0.1 --margin 0.03",
    )
    parser.add_argument(
        "--min-band",
        type=float,
        default=0.4,
        help="never use a sampling setting whose band is lower: moves under this share "
        "of the best move's probability are never played (0 allows any setting)",
    )
    parser.add_argument("--max-ais", type=int, default=3, help="AIs per level")
    parser.add_argument("--checkpoints-dir", type=Path, help="folder of the .pt checkpoints to export")
    parser.add_argument("--models-output", type=Path, help="folder for the exported models")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="accept checkpoints that are not from the final stage (a preview set only)",
    )
    args = parser.parse_args(argv)
    if bool(args.checkpoints_dir) != bool(args.models_output):
        parser.error("--checkpoints-dir and --models-output go together")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    report = json.loads(args.report.read_text(encoding="utf-8-sig"))
    if not args.preview and not any(e["final_stage"] for e in report["entries"].values()):
        raise SystemExit(
            "no checkpoint of the report is from the final stage: train to the final "
            "stage, or pass --preview for a preview set"
        )
    table, config = select_from_report(
        report, args.run, args.preview, args.gap, args.margin, args.max_ais, args.relative, args.min_band
    )
    args.output.mkdir(parents=True, exist_ok=True)
    write_level_table(table, args.output / "levels.json")
    for level in reversed(LEVELS):
        ais = table.levels[level]
        print(f"{level}: {len(ais)} AI(s)" + ("" if ais else " (the backup plays this level)"))
        for ai in ais:
            elo = ", ".join(f"{bucket} {value:.0f}" for bucket, value in ai.elo.items())
            print(f"  {ai.model}  Elo {elo}")
    print(f"backup: {table.backup}")
    print(f"wrote {args.output / 'levels.json'}")
    if args.checkpoints_dir:
        names = export_table(table, report, args.run, args.checkpoints_dir, args.models_output)
        print(f"exported {len(names)} model(s) to {args.models_output}: {', '.join(names)}")


if __name__ == "__main__":
    main()
