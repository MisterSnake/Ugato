"""Export of a network to the model files of `ai-model-format`.

`<name>.onnx` keeps the policy and value outputs only (the score-margin head
is a training signal). `<name>.json` is its manifest and `<name>.README.md`
explains the model, generated from `model_readme.md` with the same facts. The
export is built in a staging folder and moved into place only once the ONNX
model matches the network on check positions and the README's facts match the
manifest and the network; a rejected export leaves no model file.
"""

import argparse
import json
import re
import shutil
import string
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import torch
from torch import nn

from ugato_training.elo import BUCKETS
from ugato_training.encoding import FORMAT_VERSION, MAX_SEATS, PLANES, encode_games
from ugato_training.engine import Games
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings

INPUT = "board"
OUTPUTS = ("policy_logits", "value")
CHECK_SIZES = ((8, 8), (13, 17), (30, 30))
POLICY_TOLERANCE = 1e-4
VALUE_TOLERANCE = 1e-5


class ExportRejected(Exception):
    """The export failed a check; no model file was written."""


@dataclass(frozen=True)
class ModelInfo:
    checkpoint: str
    training_commit: str
    elo: dict[str, float]
    board_sizes: tuple[int, int] = (8, 30)
    # simulations, curriculum (largest size of each stage), games, iterations,
    # hardware; empty for an untrained model
    training: dict[str, Any] = field(default_factory=dict)
    level: str | None = None
    level_settings: dict[str, SamplingSettings] | None = None


class _Exported(nn.Module):
    """The network as the ONNX model sees it: board in, policy and value out."""

    def __init__(self, network: Network) -> None:
        super().__init__()
        self.network = network

    def forward(self, board: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        out = self.network(board)
        return out.policy_logits, out.value


def manifest(info: ModelInfo) -> dict[str, Any]:
    low, high = info.board_sizes
    return {
        "formatVersion": FORMAT_VERSION,
        "input": {"name": INPUT, "planes": list(PLANES)},
        "outputs": {"policy": OUTPUTS[0], "value": OUTPUTS[1]},
        "maxSeats": MAX_SEATS,
        "boardSizes": {"min": low, "max": high},
        "elo": dict(info.elo),
        "checkpoint": info.checkpoint,
        "trainingCommit": info.training_commit,
    }


def check_positions(size: tuple[int, int], count: int, seed: int = 0) -> torch.Tensor:
    """[count, 24, H, W]: positions of random legal play, each further along."""
    generator = torch.Generator().manual_seed(seed)
    games = Games.new([size] * count, num_players=2)
    cells = size[0] * size[1]
    for step in range(cells * 2 // 3):
        legal = games.legal_marks()
        active = ~games.done & ~games.choosing & (torch.arange(count) * cells // count <= step)
        weights = legal.double() + (~legal.any(dim=1, keepdim=True)).double()
        marks = torch.multinomial(weights, 1, generator=generator).flatten()
        games.mark(marks, active=active & legal.any(dim=1))
        games.choose(0, active=games.choosing)
    return encode_games(games)


def export_model(
    network: Network, folder: Path, name: str, info: ModelInfo
) -> dict[str, Path]:
    """Write `<name>.onnx` and `<name>.json` into `folder`, or raise
    `ExportRejected` and write nothing."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=folder, prefix=f".{name}-"))
    try:
        network = network.eval()
        onnx_path = staging / f"{name}.onnx"
        _export_onnx(network, onnx_path)
        _check_outputs(network, onnx_path)
        facts = manifest(info)
        (staging / f"{name}.json").write_text(
            json.dumps(facts, indent=2) + "\n", encoding="utf-8"
        )
        readme = render_readme(network, facts, info, name)
        check_readme(readme, network, facts)
        (staging / f"{name}.README.md").write_text(readme, encoding="utf-8")
        files = {}
        for path in sorted(staging.iterdir()):
            files[path.name] = path.replace(folder / path.name)
        return files
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _export_onnx(network: Network, path: Path) -> None:
    example = check_positions((9, 11), count=2)
    dims = {
        0: torch.export.Dim("B", min=1, max=1024),
        2: torch.export.Dim("H", min=8, max=30),
        3: torch.export.Dim("W", min=8, max=30),
    }
    torch.onnx.export(
        _Exported(network).eval(),
        (example,),
        path,
        input_names=[INPUT],
        output_names=list(OUTPUTS),
        dynamic_shapes={"board": dims},
        dynamo=True,
        external_data=False,
        verbose=False,
    )


def _onnx_outputs(path: Path, board: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    policy, value = session.run(list(OUTPUTS), {INPUT: board})
    return policy, value


def _check_outputs(network: Network, path: Path) -> None:
    for seed, size in enumerate(CHECK_SIZES):
        board = check_positions(size, count=3, seed=seed)
        with torch.no_grad():
            expected = network(board)
        policy, value = _onnx_outputs(path, board.numpy())
        policy_error = np.abs(policy - expected.policy_logits.numpy()).max()
        value_error = np.abs(value - expected.value.numpy()).max()
        if policy_error > POLICY_TOLERANCE or value_error > VALUE_TOLERANCE:
            raise ExportRejected(
                f"ONNX outputs differ from the network on {size[0]}x{size[1]}: "
                f"policy by {policy_error:.2e}, value by {value_error:.2e}"
            )


README_TEMPLATE = Path(__file__).with_name("model_readme.md")
SECTIONS = (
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
)
OUTPUT_ROWS = ("| `policy_logits` | `[B, H * W]` |", "| `value` | `[B, 6]` |")
# Large boards this far below small ones count as a known weakness.
WEAK_LARGE_ELO = 200


def _plane_meaning(name: str) -> tuple[str, str]:
    kind, _, seat = name.rpartition("_")
    who = {"0": "seat 0 (the mover)", "1": "seat 1 (next to move)"}.get(seat, f"seat {seat}")
    return {
        "live": (f"live (not disabled) cells of {who}", "0 or 1"),
        "disabled": (f"disabled cells of {who}", "0 or 1"),
        "present": (f"{who} is in the game, constant", "0 or 1"),
        "score": (f"score of {who}, constant", "score * 5 / (H * W)"),
    }.get(kind) or {
        "empty": ("empty cells", "0 or 1"),
        "left": ("cells of players who left, live or disabled", "0 or 1"),
        "on_board": ("on the board: 1, padding: 0 (all 1 for one board)", "0 or 1"),
        "fill_ratio": ("cells not empty over all cells, constant", "0 to 1"),
    }[name]


def _training_text(info: ModelInfo) -> str:
    training = info.training
    if not training:
        return "Not trained: random weights, for tests only."
    stages = ", ".join(f"{size}x{size}" for size in training["curriculum"])
    return (
        "Self-play from random weights, with no hand-written strategy: Gumbel "
        f"AlphaZero search with {training['simulations']} simulations per move. "
        f"Curriculum stages, by largest board: {stages}, each stage still mixing "
        f"in smaller boards. {training['games']:,} self-play games over "
        f"{training['iterations']:,} iterations. This model is checkpoint "
        f"`{info.checkpoint}`. Hardware: {training['hardware']}."
    )


def _level_text(info: ModelInfo) -> str:
    if info.level is None or info.level_settings is None:
        return "Not a difficulty level."
    rows = "\n".join(
        f"| {bucket} | {s.opening_moves} | {s.opening_temperature:g} | {s.band:g} | {s.temperature:g} |"
        for bucket, s in info.level_settings.items()
    )
    return (
        f"Difficulty level: **{info.level}**, sampling its moves per bucket with:\n\n"
        "| Bucket | Opening moves | Opening temperature | Near-best band | Temperature |\n"
        "|---|---|---|---|---|\n" + rows
    )


def _limitations_text(info: ModelInfo) -> str:
    notes = ["- Trained for 1 vs 1 only; the input and value shapes are ready for 5 seats."]
    if info.elo.get("large", 0) < info.elo.get("small", 0) - WEAK_LARGE_ELO:
        notes.append(
            "- It plays clearly weaker on large boards (21-30) than on small ones, "
            "as its ratings show: most training happens on smaller boards."
        )
    if not info.training:
        notes.append("- Random weights: it plays no better than chance.")
    return "\n".join(notes)


def render_readme(network: Network, facts: dict[str, Any], info: ModelInfo, name: str) -> str:
    """The model's README: the fixed template filled with the export's facts."""
    config = network.config
    level = f" It plays the **{info.level}** level." if info.level else ""
    return string.Template(README_TEMPLATE.read_text(encoding="utf-8")).substitute(
        name=name,
        overview_level=level,
        checkpoint=facts["checkpoint"],
        format_version=facts["formatVersion"],
        commit=facts["trainingCommit"],
        blocks_text=f"{config.blocks} residual block{'s' if config.blocks != 1 else ''}",
        channels=config.channels,
        pooled=2 * config.channels,
        head_hidden=config.head_hidden,
        parameters=f"{network.exported_parameter_count():,}",
        min_size=facts["boardSizes"]["min"],
        max_size=facts["boardSizes"]["max"],
        plane_rows="\n".join(
            f"| {index} | `{plane}` | {meaning} | {values} |"
            for index, plane in enumerate(facts["input"]["planes"])
            for meaning, values in [_plane_meaning(plane)]
        ),
        elo_rows="\n".join(f"| {bucket} | {elo:g} |" for bucket, elo in facts["elo"].items()),
        training=_training_text(info),
        level_section=_level_text(info),
        limitations=_limitations_text(info),
    )


def check_readme(text: str, network: Network, facts: dict[str, Any]) -> None:
    """Reject a README whose facts differ from the manifest or the network."""
    problems = []
    if re.findall(r"^## (.+)$", text, re.M) != list(SECTIONS):
        problems.append("sections missing or out of order")
    count = re.search(r"Total parameters: \*\*([\d,]+)\*\*", text)
    if not count or int(count.group(1).replace(",", "")) != network.exported_parameter_count():
        problems.append("parameter count")
    if re.findall(r"^\| \d+ \| `(\w+)` \|", text, re.M) != facts["input"]["planes"]:
        problems.append("plane list")
    if not all(row in text for row in OUTPUT_ROWS):
        problems.append("output shapes")
    if not all(f"| {bucket} | {elo:g} |" in text for bucket, elo in facts["elo"].items()):
        problems.append("Elo ratings")
    for line in (
        f"- formatVersion: {facts['formatVersion']}",
        f"- Checkpoint: {facts['checkpoint']}",
        f"- Training commit: {facts['trainingCommit']}",
    ):
        if line not in text:
            problems.append(line)
    if problems:
        raise ExportRejected("README does not match the model: " + ", ".join(problems))


TINY_NETWORK = NetworkConfig(blocks=1, channels=8, head_hidden=8)


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return result.stdout.strip()


def main(argv: list[str] | None = None) -> None:
    """Export a checkpoint, or a tiny random-weight model for tests.

        python -m ugato_training.export --checkpoint runs/main/checkpoints/ckpt_00310.pt \\
            --name hard --elo small=812,medium=640,large=410 --output exports
        python -m ugato_training.export --tiny --seed 1 --name tiny1 --output exports
    """
    parser = argparse.ArgumentParser(description="Export a model to ONNX with its manifest.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--checkpoint", type=Path, help="a checkpoint of a training run")
    source.add_argument("--tiny", action="store_true", help="a tiny random-weight test model")
    parser.add_argument("--seed", type=int, default=0, help="weights of a --tiny model")
    parser.add_argument("--name", required=True, help="file name of the model, without extension")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint-id", help="defaults to the checkpoint file name")
    parser.add_argument("--elo", default="", help="small=..,medium=..,large=..")
    parser.add_argument("--commit", help="commit of the training code; defaults to HEAD")
    args = parser.parse_args(argv)

    elo = dict.fromkeys(BUCKETS, 0)
    for pair in filter(None, args.elo.split(",")):
        bucket, value = pair.split("=")
        elo[bucket] = float(value)
    if args.tiny:
        torch.manual_seed(args.seed)
        network = Network(TINY_NETWORK)
        checkpoint_id = args.checkpoint_id or f"tiny-random-seed-{args.seed}"
    else:
        saved = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
        network = Network(saved["network_config"])
        network.load_state_dict(saved["network"])
        checkpoint_id = args.checkpoint_id or args.checkpoint.stem
    info = ModelInfo(checkpoint_id, args.commit or _git_commit(), elo)
    files = export_model(network, args.output, args.name, info)
    print("exported " + ", ".join(sorted(files)))


if __name__ == "__main__":
    main()
