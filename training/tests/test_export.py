"""ONNX export, manifest and the export checks (`ai-model-format`)."""

import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import pytest
import torch

from ugato_training import export as export_module
from ugato_training.encoding import FORMAT_VERSION, PLANES
from ugato_training.export import ExportRejected, ModelInfo, check_positions, export_model
from ugato_training.export import main as export_main
from ugato_training.network import Network, NetworkConfig


@pytest.fixture(scope="module")
def network() -> Network:
    torch.manual_seed(0)
    return Network(NetworkConfig(blocks=2, channels=16, head_hidden=16)).eval()


def info() -> ModelInfo:
    return ModelInfo(
        checkpoint="run1_ckpt_00310",
        training_commit="0123456789abcdef0123456789abcdef01234567",
        elo={"small": 812.5, "medium": 640.0, "large": 410.25},
    )


@pytest.fixture(scope="module")
def exported(network: Network, tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("export")
    export_model(network, folder, "hard", info())
    return folder


def test_the_model_files_exist(exported: Path) -> None:
    assert {path.name for path in exported.iterdir()} == {"hard.onnx", "hard.json", "hard.README.md"}


def test_the_input_is_board_with_dynamic_batch_and_board_size(exported: Path) -> None:
    graph = onnx.load(exported / "hard.onnx").graph

    (board,) = graph.input
    assert board.name == "board"
    dims = board.type.tensor_type.shape.dim
    assert board.type.tensor_type.elem_type == onnx.TensorProto.FLOAT
    assert dims[1].dim_value == 24
    assert all(dims[i].dim_param for i in (0, 2, 3))


def test_the_outputs_are_policy_and_value_only(exported: Path) -> None:
    graph = onnx.load(exported / "hard.onnx").graph

    assert [output.name for output in graph.output] == ["policy_logits", "value"]


def test_the_model_matches_the_network_on_check_positions(
    exported: Path, network: Network
) -> None:
    session = ort.InferenceSession(exported / "hard.onnx", providers=["CPUExecutionProvider"])
    for size in ((8, 8), (12, 30), (30, 30)):
        board = check_positions(size, count=3)
        policy, value = session.run(None, {"board": board.numpy()})
        with torch.no_grad():
            expected = network(board)
        assert policy.shape == (3, size[0] * size[1])
        assert value.shape == (3, 6)
        assert np.allclose(policy, expected.policy_logits.numpy(), atol=1e-4)
        assert np.allclose(value, expected.value.numpy(), atol=1e-5)
        assert np.allclose(value.sum(axis=1), 1, atol=1e-5)


def test_the_manifest_has_every_field(exported: Path) -> None:
    manifest = json.loads((exported / "hard.json").read_text())

    assert manifest == {
        "formatVersion": FORMAT_VERSION,
        "input": {"name": "board", "planes": list(PLANES)},
        "outputs": {"policy": "policy_logits", "value": "value"},
        "maxSeats": 5,
        "boardSizes": {"min": 8, "max": 30},
        "elo": {"small": 812.5, "medium": 640.0, "large": 410.25},
        "checkpoint": "run1_ckpt_00310",
        "trainingCommit": "0123456789abcdef0123456789abcdef01234567",
    }


def test_an_export_that_differs_from_the_network_is_rejected(
    network: Network, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = export_module._onnx_outputs

    def drifted(path: Path, board: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        policy, value = real(path, board)
        return policy + 1e-2, value

    monkeypatch.setattr(export_module, "_onnx_outputs", drifted)

    with pytest.raises(ExportRejected):
        export_model(network, tmp_path, "hard", info())

    assert list(tmp_path.iterdir()) == []


def test_the_export_command_makes_tiny_random_test_models(tmp_path: Path) -> None:
    for seed in (1, 2):
        export_main(["--tiny", "--seed", str(seed), "--name", f"tiny{seed}", "--output", str(tmp_path)])

    for seed in (1, 2):
        manifest = json.loads((tmp_path / f"tiny{seed}.json").read_text())
        assert manifest["formatVersion"] == FORMAT_VERSION
        assert manifest["checkpoint"] == f"tiny-random-seed-{seed}"
        assert manifest["elo"] == {"small": 0, "medium": 0, "large": 0}
        session = ort.InferenceSession(tmp_path / f"tiny{seed}.onnx", providers=["CPUExecutionProvider"])
        policy, value = session.run(None, {"board": check_positions((8, 8), 1).numpy()})
        assert policy.shape == (1, 64) and value.shape == (1, 6)
    one, two = ((tmp_path / f"tiny{seed}.onnx").read_bytes() for seed in (1, 2))
    assert one != two, "different seeds give different weights"
    assert (tmp_path / "tiny1.onnx").stat().st_size < 100_000
