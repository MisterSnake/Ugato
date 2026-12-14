"""Start or resume a training run.

    python -m ugato_training.train --output runs/main --iterations 50
    python -m ugato_training.train --output /kaggle/working/run \\
        --resume-from /kaggle/input/<previous-output>/run --device cuda --max-hours 11
    python -m ugato_training.train --output runs/main --resume-from runs/main --next-stage
    python -m ugato_training.train --output runs/v4 --resume-from runs/v2 --config runs/v4.json

A resumed run is copied from `--resume-from` into `--output` first, so the
previous output is never changed (on Kaggle it is a read-only input). With
`--config`, a resumed run changes the settings the file gives and keeps the rest.
"""

import argparse
import json
import shutil
import time
from pathlib import Path

from ugato_training.config import from_dict, override
from ugato_training.keep_awake import keep_awake
from ugato_training.run import Run, RunConfig


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, required=True, help="folder of this run")
    parser.add_argument("--resume-from", type=Path, help="output folder of a previous session")
    parser.add_argument(
        "--config", type=Path, help="JSON settings of a new run, or changed settings of a resumed one"
    )
    parser.add_argument("--iterations", type=int, default=1_000_000)
    parser.add_argument("--max-hours", type=float, help="stop starting iterations after this")
    parser.add_argument("--device", help="cpu or cuda; defaults to the run's setting")
    parser.add_argument(
        "--next-stage", action="store_true", help="move a resumed run to the next curriculum stage"
    )
    args = parser.parse_args(argv)
    if args.next_stage and not args.resume_from:
        parser.error("--next-stage moves a resumed run on: give --resume-from")
    return args


def main(argv: list[str] | None = None) -> None:
    started = time.monotonic()
    args = parse_args(argv)
    if args.resume_from:
        if args.resume_from.resolve() != args.output.resolve():
            shutil.copytree(args.resume_from, args.output, dirs_exist_ok=True)
        changes = _settings(args.config) if args.config else None
        run = Run.resume(args.output, device=args.device, changes=changes)
        if args.next_stage:
            if run.curriculum.is_final(run.stage):
                raise SystemExit(f"stage {run.stage} is the final stage: there is no next stage")
            run.advance_stage()
            size = run.curriculum.max_size(run.stage)
            print(f"moved to stage {run.stage} (boards up to {size}x{size})", flush=True)
    else:
        settings = _settings(args.config) if args.config else {}
        if args.device:
            settings["device"] = args.device
        run = Run.start(from_dict(RunConfig, settings), args.output)
    deadline = None if args.max_hours is None else started + args.max_hours * 3600
    with keep_awake():
        run.run(args.iterations, deadline=deadline)
    print(f"run at iteration {run.iteration}, stage {run.stage}, best from {run.best_iteration}")


def _settings(path: Path) -> dict:
    # utf-8-sig also reads files written with a byte order mark.
    return json.loads(path.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    main()
