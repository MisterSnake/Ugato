"""The README written next to every exported model."""

import json
import re
from pathlib import Path

import pytest
import torch

from ugato_training import export as export_module
from ugato_training.encoding import PLANES
from ugato_training.export import ExportRejected, ModelInfo, export_model
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings

SECTIONS = [
    "Overview",
    "Architecture",
    "Input",
    "Outputs",
    "Design decisions",
    "Training",
    "Evaluation",
    "Limitations",
    "Usage",
    "Versioning",
]


def info() -> ModelInfo:
    return ModelInfo(
        checkpoint="run1_ckpt_00310",
        training_commit="0123456789abcdef0123456789abcdef01234567",
        elo={"small": 812.5, "medium": 640.0, "large": 310.0},
        training={
            "simulations": 16,
            "curriculum": [10, 12, 16, 20, 25, 30],
            "games": 51200,
            "iterations": 800,
            "hardware": "Kaggle T4 and a Ryzen AI 7 350 laptop",
        },
        level="medium",
        level_settings={
            "small": SamplingSettings(opening_moves=4, opening_temperature=1.0, band=0.8, temperature=0.5),
            "medium": SamplingSettings(band=0.8),
            "large": SamplingSettings(band=0.9),
        },
    )


@pytest.fixture(scope="module")
def network() -> Network:
    torch.manual_seed(0)
    return Network(NetworkConfig(blocks=2, channels=16, head_hidden=16)).eval()


@pytest.fixture(scope="module")
def readme(network: Network, tmp_path_factory: pytest.TempPathFactory) -> tuple[str, dict]:
    folder = tmp_path_factory.mktemp("export")
    export_model(network, folder, "medium", info())
    text = (folder / "medium.README.md").read_text(encoding="utf-8")
    return text, json.loads((folder / "medium.json").read_text())


def section(text: str, name: str) -> str:
    match = re.search(rf"^## {name}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert match, name
    return match.group(1)


def test_every_section_is_there_in_order(readme: tuple[str, dict]) -> None:
    text, _ = readme
    headings = re.findall(r"^## (.+)$", text, re.M)

    assert headings == SECTIONS


def test_the_parameter_count_is_the_exported_networks(
    readme: tuple[str, dict], network: Network
) -> None:
    architecture = section(readme[0], "Architecture")
    margin = sum(p.numel() for p in network.margin_head.parameters())

    assert network.exported_parameter_count() == network.parameter_count() - margin
    assert f"Total parameters: **{network.exported_parameter_count():,}**" in architecture
    assert "2 residual blocks" in architecture and "16 channels" in architecture
    assert "score-margin" in architecture and "removed at export" in architecture


def test_planes_and_outputs_match_the_manifest(readme: tuple[str, dict]) -> None:
    text, manifest = readme

    planes = re.findall(r"^\| \d+ \| `(\w+)` \|", section(text, "Input"), re.M)
    assert planes == manifest["input"]["planes"] == list(PLANES)
    outputs = section(text, "Outputs")
    assert "| `policy_logits` | `[B, H * W]` |" in outputs
    assert "| `value` | `[B, 6]` |" in outputs


def test_design_decisions_explain_each_choice(readme: tuple[str, dict]) -> None:
    decisions = section(readme[0], "Design decisions").lower()

    for topic in ("fully convolutional", "mover", "one entry per seat", "not masked", "score-margin"):
        assert topic in decisions


def test_training_evaluation_and_limitations(readme: tuple[str, dict]) -> None:
    text, manifest = readme

    training = section(text, "Training")
    assert "16 simulations" in training and "51,200" in training and "800" in training
    assert "30x30" in training and "Kaggle T4" in training and "run1_ckpt_00310" in training
    evaluation = section(text, "Evaluation")
    for bucket, elo in manifest["elo"].items():
        assert f"| {bucket} | {elo:g} |" in evaluation
    assert "medium" in evaluation and "0.8" in evaluation
    limitations = section(text, "Limitations")
    assert "1 vs 1" in limitations
    assert "large boards" in limitations  # rated far below small boards


def test_usage_and_versioning(readme: tuple[str, dict]) -> None:
    text, manifest = readme

    assert "onnxruntime" in section(text, "Usage")
    versioning = section(text, "Versioning")
    assert f"- formatVersion: {manifest['formatVersion']}" in versioning
    assert f"- Checkpoint: {manifest['checkpoint']}" in versioning
    assert f"- Training commit: {manifest['trainingCommit']}" in versioning


@pytest.mark.parametrize("broken", ["missing", "wrong_count", "wrong_elo"])
def test_a_missing_or_mismatched_readme_is_rejected(
    broken: str, network: Network, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = export_module.render_readme

    def tampered(*args) -> str:
        text = real(*args)
        if broken == "missing":
            return ""
        if broken == "wrong_count":
            return re.sub(r"Total parameters: \*\*[\d,]+\*\*", "Total parameters: **1**", text)
        return text.replace("| small | 812.5 |", "| small | 900 |")

    monkeypatch.setattr(export_module, "render_readme", tampered)

    with pytest.raises(ExportRejected):
        export_model(network, tmp_path, "medium", info())

    assert list(tmp_path.iterdir()) == []
