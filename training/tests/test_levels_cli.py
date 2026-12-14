"""From a ladder report to the level table: candidates, ratings and levels.json."""

import json
from pathlib import Path
from typing import Any

import pytest

from ugato_training.ladder_cli import player_name
from ugato_training.levels import LevelConfig
from ugato_training.levels_cli import (
    candidates_from_report,
    main,
    rate_from_report,
    select_from_report,
)
from ugato_training.sampling import SamplingSettings

STRONG = {"opening_moves": 1, "opening_temperature": 1.0, "band": 0.95, "temperature": 0.0}
EASY = {"opening_moves": 4, "opening_temperature": 1.0, "band": 0.0, "temperature": 1.0}

# Elo of (checkpoint, setting) on every bucket, 200 apart from 900 down.
STRONG_ELO = {"ckpt_00100": 300, "ckpt_00200": 500, "ckpt_00300": 700, "ckpt_00400": 900}
# The Easy setting plays 250 Elo weaker.
ELO = {(c, 0): elo for c, elo in STRONG_ELO.items()} | {
    (c, 1): elo - 250 for c, elo in STRONG_ELO.items()
}


def report(final_stage: bool = False) -> dict[str, Any]:
    entries, ratings = {}, {bucket: {"random": 0.0} for bucket in ("small", "medium", "large")}
    for (checkpoint, setting), elo in ELO.items():
        name = player_name(checkpoint, setting)
        entries[name] = {
            "checkpoint": checkpoint,
            "setting": setting,
            "iteration": int(checkpoint.split("_")[1]),
            "stage": 2 if final_stage else 0,
            "final_stage": final_stage,
        }
        for bucket in ratings:
            ratings[bucket][name] = float(elo)
    return {
        "players": ["random", *entries],
        "games": 0,
        "ratings": ratings,
        "settings": [STRONG, EASY],
        "entries": entries,
    }


def test_there_is_one_candidate_per_checkpoint_named_for_its_run() -> None:
    candidates = candidates_from_report(report(final_stage=True), run="v5", preview=False)

    assert [c.name for c in candidates] == ["ckpt_00100", "ckpt_00200", "ckpt_00300", "ckpt_00400"]
    first = candidates[0]
    assert (first.model, first.run, first.iteration) == ("v5_ckpt_00100", "v5", 100)
    assert all(c.final_stage for c in candidates)


def test_only_final_stage_checkpoints_are_candidates_unless_this_is_a_preview() -> None:
    assert not any(c.final_stage for c in candidates_from_report(report(), "v5", preview=False))
    assert all(c.final_stage for c in candidates_from_report(report(), "v5", preview=True))


def test_the_rating_is_that_of_the_player_with_that_setting() -> None:
    candidates = {c.name: c for c in candidates_from_report(report(), "v5", preview=True)}
    rate = rate_from_report(report())

    assert rate(candidates["ckpt_00400"], SamplingSettings(**STRONG), "small") == 900
    assert rate(candidates["ckpt_00400"], SamplingSettings(**EASY), "large") == 650


def test_a_candidate_not_rated_with_a_setting_is_unavailable_for_it() -> None:
    data = report()
    del data["ratings"]["small"][player_name("ckpt_00100", 1)]
    candidate = {c.name: c for c in candidates_from_report(data, "v5", preview=True)}["ckpt_00100"]

    with pytest.raises(KeyError):
        rate_from_report(data)(candidate, SamplingSettings(**EASY), "small")


def test_the_levels_come_from_the_ratings_with_very_hard_on_the_best() -> None:
    table, config = select_from_report(report(), run="v5", preview=True)

    assert isinstance(config, LevelConfig)
    assert [ai.model for ai in table.levels["very_hard"]] == ["v5_ckpt_00400"]
    assert [ai.model for ai in table.levels["hard"]] == ["v5_ckpt_00300"]
    assert [ai.model for ai in table.levels["medium"]] == ["v5_ckpt_00200"]
    assert [ai.model for ai in table.levels["easy"]] == ["v5_ckpt_00100"]


def test_the_gap_and_margin_can_be_changed() -> None:
    table, _ = select_from_report(report(), "v5", preview=True, gap=400, margin=100)

    # Targets 900, 500, 100, -300: Hard (500) and Medium (100) find a candidate
    # only through the Easy setting; Easy has none.
    assert table.levels["very_hard"][0].model == "v5_ckpt_00400"
    assert table.levels["easy"] == []


def test_no_ai_plays_from_a_band_below_the_minimum() -> None:
    # The Easy setting (band 0) samples from moves far from the best.
    table, _ = select_from_report(report(), "v5", preview=True, min_band=0.4)

    used = [s for level in table.levels.values() for ai in level for s in ai.settings.values()]
    assert used and all(setting.band >= 0.4 for setting in used)


def test_a_minimum_band_that_leaves_no_setting_is_refused() -> None:
    with pytest.raises(ValueError, match="band"):
        select_from_report(report(), "v5", preview=True, min_band=0.99)


def test_main_keeps_every_ai_inside_the_default_minimum_band(tmp_path: Path) -> None:
    report_file = tmp_path / "ladder_report.json"
    report_file.write_text(json.dumps(report()), encoding="utf-8")

    main(["--report", str(report_file), "--run", "v5", "--output", str(tmp_path / "out"), "--preview"])

    table = json.loads((tmp_path / "out" / "levels.json").read_text(encoding="utf-8"))
    bands = [
        s["band"] for level in ("easy", "medium", "hard", "very_hard") for ai in table[level]
        for s in ai["settings"].values()
    ]
    assert bands and min(bands) >= 0.4


def test_main_can_lower_the_minimum_band(tmp_path: Path) -> None:
    report_file = tmp_path / "ladder_report.json"
    report_file.write_text(json.dumps(report()), encoding="utf-8")

    main(["--report", str(report_file), "--run", "v5", "--output", str(tmp_path / "out"), "--preview",
          "--min-band", "0", "--gap", "400", "--margin", "100"])

    table = json.loads((tmp_path / "out" / "levels.json").read_text(encoding="utf-8"))
    bands = {s["band"] for level in ("easy", "medium", "hard", "very_hard") for ai in table[level]
             for s in ai["settings"].values()}
    assert 0.0 in bands


def test_main_writes_levels_json_for_the_backend(tmp_path: Path) -> None:
    report_file = tmp_path / "ladder_report.json"
    report_file.write_text(json.dumps(report()), encoding="utf-8")

    main(["--report", str(report_file), "--run", "v5", "--output", str(tmp_path / "out"), "--preview"])

    table = json.loads((tmp_path / "out" / "levels.json").read_text(encoding="utf-8"))
    assert set(table) == {"easy", "medium", "hard", "very_hard", "backup"}
    assert table["very_hard"][0]["model"] == "v5_ckpt_00400"
    assert table["very_hard"][0]["settings"]["small"]["band"] == 0.95
    assert table["backup"].startswith("v5_ckpt_")
    assert not table["backup"].endswith(".onnx")


def test_main_refuses_a_report_with_no_final_stage_checkpoint(tmp_path: Path) -> None:
    report_file = tmp_path / "ladder_report.json"
    report_file.write_text(json.dumps(report()), encoding="utf-8")

    with pytest.raises(SystemExit, match="final stage"):
        main(["--report", str(report_file), "--run", "v5", "--output", str(tmp_path / "out")])


def save_tiny_checkpoints(folder: Path, names: list[str]) -> None:
    import torch

    from ugato_training.network import Network, NetworkConfig

    folder.mkdir(parents=True, exist_ok=True)
    for seed, name in enumerate(names):
        torch.manual_seed(seed)
        net = Network(NetworkConfig(blocks=1, channels=8, head_hidden=8))
        torch.save(
            {"iteration": 1, "stage": 0, "final_stage": False,
             "network_config": net.config, "network": net.state_dict()},
            folder / f"{name}.pt",
        )


def test_every_model_of_the_table_and_the_backup_is_exported(tmp_path: Path) -> None:
    from ugato_training.levels_cli import export_table

    data = report()
    table, _ = select_from_report(data, "v5", preview=True)
    save_tiny_checkpoints(tmp_path / "ckpts", list(STRONG_ELO))

    export_table(table, data, "v5", tmp_path / "ckpts", tmp_path / "models")

    models = {ai.model for level in table.levels.values() for ai in level} | {table.backup}
    files = {path.name for path in (tmp_path / "models").iterdir()}
    assert files == {f"{m}{ext}" for m in models for ext in (".onnx", ".json", ".README.md")}
    manifest = json.loads((tmp_path / "models" / "v5_ckpt_00400.json").read_text(encoding="utf-8"))
    assert manifest["elo"] == {"small": 900, "medium": 900, "large": 900}
    assert manifest["checkpoint"] == "ckpt_00400"


def test_main_exports_when_given_the_checkpoints(tmp_path: Path) -> None:
    report_file = tmp_path / "ladder_report.json"
    report_file.write_text(json.dumps(report()), encoding="utf-8")
    save_tiny_checkpoints(tmp_path / "ckpts", list(STRONG_ELO))

    main([
        "--report", str(report_file), "--run", "v5", "--output", str(tmp_path / "out"), "--preview",
        "--checkpoints-dir", str(tmp_path / "ckpts"), "--models-output", str(tmp_path / "models"),
    ])

    assert (tmp_path / "models" / "v5_ckpt_00400.onnx").is_file()
    assert (tmp_path / "out" / "levels.json").is_file()
