"""The run entry point used locally and on Kaggle."""

import json
from pathlib import Path

import pytest
import torch

from ugato_training.train import main

TINY = {
    "network": {"blocks": 1, "channels": 8, "head_hidden": 16},
    "selfplay": {"search": {"simulations": 2, "considered": 2}, "opening_moves": 2},
    "train": {"batch_size": 16},
    "games_per_iteration": 2,
    "train_steps_per_iteration": 2,
    "save_every": 10,
    "gate": {"games": 2},
    "curriculum": {"max_sizes": [8]},
}


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    path = tmp_path / "tiny.json"
    path.write_text(json.dumps(TINY))
    return path


def test_a_config_file_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    """Windows PowerShell 5.1 writes UTF-8 files with a byte order mark."""
    path = tmp_path / "bom.json"
    path.write_text(json.dumps(TINY), encoding="utf-8-sig")

    main(["--output", str(tmp_path / "run"), "--config", str(path), "--iterations", "1"])

    assert (tmp_path / "run" / "state.pt").exists()


def checkpoints(folder: Path) -> list[str]:
    return sorted(path.name for path in (folder / "checkpoints").iterdir())


def test_starts_fresh_without_a_previous_output(tmp_path: Path, config_file: Path) -> None:
    main(["--output", str(tmp_path / "one"), "--config", str(config_file), "--iterations", "2"])

    assert checkpoints(tmp_path / "one") == ["ckpt_00002.pt"]
    assert (tmp_path / "one" / "state.pt").exists()


def test_resumes_from_a_previous_output_without_changing_it(
    tmp_path: Path, config_file: Path
) -> None:
    first, second = tmp_path / "one", tmp_path / "two"
    main(["--output", str(first), "--config", str(config_file), "--iterations", "2"])
    before = {path.name: path.read_bytes() for path in first.rglob("*") if path.is_file()}

    main(["--output", str(second), "--resume-from", str(first), "--iterations", "1"])

    assert checkpoints(second) == ["ckpt_00002.pt", "ckpt_00003.pt"]
    after = {path.name: path.read_bytes() for path in first.rglob("*") if path.is_file()}
    assert after == before, "the previous output is read only (a Kaggle input)"


def test_a_config_changes_only_the_settings_it_gives_in_a_resumed_run(
    tmp_path: Path, config_file: Path
) -> None:
    main(["--output", str(tmp_path / "one"), "--config", str(config_file), "--iterations", "1"])
    changes = tmp_path / "changes.json"
    changes.write_text(json.dumps({"train": {"learning_rate": 3e-4}, "gate": {"games": 0}}))

    main([
        "--output", str(tmp_path / "two"),
        "--resume-from", str(tmp_path / "one"),
        "--config", str(changes),
        "--iterations", "1",
    ])

    config = torch.load(tmp_path / "two" / "state.pt", weights_only=False)["config"]
    assert (config.train.learning_rate, config.gate.games) == (3e-4, 0)
    assert config.train.batch_size == 16 and config.games_per_iteration == 2


def test_stops_when_the_time_budget_is_spent(tmp_path: Path, config_file: Path) -> None:
    main([
        "--output", str(tmp_path / "one"),
        "--config", str(config_file),
        "--iterations", "100",
        "--max-hours", "0",
    ])

    assert not (tmp_path / "one" / "checkpoints").exists()


def stage_of(folder: Path) -> int:
    return torch.load(folder / "state.pt", weights_only=False)["stage"]


def test_next_stage_moves_a_resumed_run_on(tmp_path: Path) -> None:
    config = tmp_path / "two_stages.json"
    config.write_text(json.dumps({**TINY, "curriculum": {"max_sizes": [8, 9]}}))
    run = tmp_path / "run"
    main(["--output", str(run), "--config", str(config), "--iterations", "1"])
    assert stage_of(run) == 0

    main(["--output", str(run), "--resume-from", str(run), "--next-stage", "--iterations", "1"])

    assert stage_of(run) == 1
    last = json.loads((run / "progress.jsonl").read_text().splitlines()[-1])
    assert (last["stage"], last["max_size"]) == (1, 9)


def test_next_stage_needs_a_run_to_resume(tmp_path: Path, config_file: Path) -> None:
    with pytest.raises(SystemExit):
        main(["--output", str(tmp_path / "one"), "--config", str(config_file), "--next-stage"])


def test_next_stage_refuses_to_go_past_the_final_stage(tmp_path: Path, config_file: Path) -> None:
    run = tmp_path / "run"
    main(["--output", str(run), "--config", str(config_file), "--iterations", "1"])

    with pytest.raises(SystemExit):
        main(["--output", str(run), "--resume-from", str(run), "--next-stage"])
    assert stage_of(run) == 0
