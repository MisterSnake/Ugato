"""Loading the models and the level table."""

import json
import shutil
from pathlib import Path
from random import Random

import numpy as np
import pytest

from app.bot.encoding import EMPTY_PLANE, ON_BOARD_PLANE
from app.bot.models import (
    ModelRefused,
    bucket,
    check_manifest,
    load_model,
    load_model_set,
)

MODELS = Path(__file__).parents[1] / "fixtures" / "models"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A copy of the fixture models, free to edit."""
    copy = tmp_path / "models"
    shutil.copytree(MODELS, copy)
    return copy


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def test_a_supported_manifest_is_accepted() -> None:
    check_manifest(json.loads((MODELS / "tiny0.json").read_text()))


def test_an_unsupported_format_version_is_refused() -> None:
    manifest = json.loads((MODELS / "tiny0.json").read_text())
    manifest["formatVersion"] = 2
    with pytest.raises(ModelRefused):
        check_manifest(manifest)


def test_planes_in_another_order_are_refused() -> None:
    manifest = json.loads((MODELS / "tiny0.json").read_text())
    planes = manifest["input"]["planes"]
    planes[0], planes[1] = planes[1], planes[0]
    with pytest.raises(ModelRefused):
        check_manifest(manifest)


def test_a_loaded_model_runs_any_board_size() -> None:
    model = load_model(MODELS, "tiny0")
    for height, width in [(8, 8), (8, 10), (30, 30)]:
        boards = np.zeros((2, 24, height, width), dtype=np.float32)
        boards[:, ON_BOARD_PLANE] = boards[:, EMPTY_PLANE] = 1
        logits, value = model.run(boards)
        assert logits.shape == (2, height * width)
        assert value.shape == (2, 6)
        np.testing.assert_allclose(value.sum(axis=1), 1, atol=1e-5)


def test_each_level_maps_to_its_ais_with_settings_per_bucket() -> None:
    models = load_model_set(MODELS)

    assert models.available
    assert [ai.name for ai in models.levels["easy"]] == ["tiny0"]
    assert [ai.name for ai in models.levels["medium"]] == ["tiny1", "tiny2"]
    easy = models.levels["easy"][0]
    assert easy.settings_for(10, 10).temperature == 1.0
    assert easy.settings_for(25, 20).temperature == 2.0


def test_very_hard_has_its_own_ais_and_a_table_without_it_falls_back(folder: Path) -> None:
    assert [ai.name for ai in load_model_set(MODELS).levels["very_hard"]] == ["tiny0"]

    edit_json(folder / "levels.json", lambda table: table.pop("very_hard"))
    models = load_model_set(folder)

    assert models.levels["very_hard"] == []
    assert models.pick("very_hard", Random(0)).model is models.backup


def test_a_refused_model_is_left_out_while_the_others_stay(folder: Path) -> None:
    edit_json(folder / "tiny1.json", lambda m: m.update(formatVersion=99))

    models = load_model_set(folder)

    assert [ai.name for ai in models.levels["medium"]] == ["tiny2"]
    assert models.available


def test_a_level_with_no_ai_left_plays_with_the_backup(folder: Path) -> None:
    (folder / "tiny1.onnx").unlink()
    edit_json(folder / "tiny2.json", lambda m: m.update(formatVersion=99))

    models = load_model_set(folder)

    assert models.levels["medium"] == []
    assert models.available
    assert models.pick("medium", Random(0)).model is models.backup


def test_without_the_backup_the_mode_is_unavailable(folder: Path) -> None:
    (folder / "tiny0.onnx").unlink()

    assert not load_model_set(folder).available


def test_without_any_model_the_mode_is_unavailable(tmp_path: Path) -> None:
    assert not load_model_set(tmp_path / "missing").available


def test_each_ai_of_a_level_gets_picked_and_a_seed_repeats_its_pick() -> None:
    models = load_model_set(MODELS)

    picked = {models.pick("medium", Random(seed)).name for seed in range(30)}

    assert picked == {"tiny1", "tiny2"}
    assert models.pick("medium", Random(5)).name == models.pick("medium", Random(5)).name


@pytest.mark.parametrize(
    "width, height, expected",
    [(10, 10, "small"), (12, 8, "small"), (13, 8, "medium"), (20, 20, "medium"), (25, 20, "large")],
)
def test_the_bucket_follows_the_larger_dimension(width: int, height: int, expected: str) -> None:
    assert bucket(width, height) == expected
