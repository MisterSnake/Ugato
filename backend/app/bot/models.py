"""The models of the AI player and the level table that maps difficulties to them.

The folder holds `levels.json` (from the training pipeline's ladder) and, for
each model it names, `<model>.onnx` with its manifest `<model>.json`. A model
the backend cannot use is logged and left out of its level; a level left with
no AI plays with the backup model. The mode is available only while the
backup model is loaded.
"""

import json
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from typing import Any, Protocol

import numpy as np

from app.bot.encoding import FORMAT_VERSION, PLANES
from app.bot.sampling import SamplingSettings

logger = logging.getLogger(__name__)

LEVELS = ("easy", "medium", "hard", "very_hard")
BUCKETS = ("small", "medium", "large")
LEVEL_TABLE = "levels.json"
DEFAULT_MODELS_DIR = Path(__file__).parents[2] / "models"


class Model(Protocol):
    """A network: [B, 24, H, W] boards to ([B, H * W] logits, [B, 6] value)."""

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]: ...


class ModelRefused(Exception):
    """A model the backend does not support or could not load."""


class OnnxModel:
    """A model run with ONNX Runtime on one thread."""

    def __init__(self, path: Path, manifest: Mapping[str, Any]) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(path), options, providers=["CPUExecutionProvider"]
        )
        self._input = manifest["input"]["name"]
        self._outputs = [manifest["outputs"]["policy"], manifest["outputs"]["value"]]

    def run(self, boards: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        logits, value = self._session.run(
            self._outputs, {self._input: boards.astype(np.float32, copy=False)}
        )
        return logits, value


def check_manifest(manifest: Mapping[str, Any]) -> None:
    """Refuse a model whose format the backend does not support."""
    if manifest.get("formatVersion") != FORMAT_VERSION:
        raise ModelRefused(f"unsupported formatVersion {manifest.get('formatVersion')!r}")
    if list(manifest.get("input", {}).get("planes", [])) != list(PLANES):
        raise ModelRefused("the input planes differ from this backend's")


def load_model(folder: Path, name: str) -> Model:
    try:
        manifest = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        check_manifest(manifest)
        return OnnxModel(folder / f"{name}.onnx", manifest)
    except ModelRefused:
        raise
    except Exception as error:
        raise ModelRefused(f"could not load: {error}") from error


@dataclass(frozen=True)
class AI:
    """One AI of a level: its model and its sampling settings per bucket."""

    name: str
    model: Model
    settings: Mapping[str, SamplingSettings]

    def settings_for(self, width: int, height: int) -> SamplingSettings:
        return self.settings[bucket(width, height)]


@dataclass
class ModelSet:
    levels: dict[str, list[AI]] = field(default_factory=dict)
    backup: Model | None = None

    @property
    def available(self) -> bool:
        return self.backup is not None

    def pick(self, level: str, rng: Random) -> AI:
        """One of the level's AIs, or the backup when it has none left."""
        ais = self.levels.get(level, [])
        if not ais:
            return AI("backup", self.backup, dict.fromkeys(BUCKETS, SamplingSettings()))
        return ais[rng.randrange(len(ais))]


def bucket(width: int, height: int) -> str:
    """The board-size bucket, by the larger dimension."""
    size = max(width, height)
    return "small" if size <= 12 else "medium" if size <= 20 else "large"


def _settings(data: Mapping[str, Any]) -> SamplingSettings:
    return SamplingSettings(
        opening_moves=int(data.get("openingMoves", 0)),
        opening_temperature=float(data.get("openingTemperature", 1.0)),
        band=float(data.get("band", 1.0)),
        temperature=float(data.get("temperature", 0.0)),
    )


def load_model_set(folder: Path) -> ModelSet:
    """Every usable model of the folder's level table. Missing folder or table:
    an empty set, so the mode is unavailable."""
    table_path = folder / LEVEL_TABLE
    if not table_path.is_file():
        logger.info("no AI level table at %s: games against the AI are off", table_path)
        return ModelSet()
    table = json.loads(table_path.read_text(encoding="utf-8"))
    loaded: dict[str, Model | None] = {}

    def model(name: str) -> Model | None:
        if name not in loaded:
            try:
                loaded[name] = load_model(folder, name)
            except ModelRefused as error:
                logger.error("AI model %s refused: %s", name, error)
                loaded[name] = None
        return loaded[name]

    models = ModelSet(backup=model(table.get("backup", "")))
    for level in LEVELS:
        ais = []
        for entry in table.get(level, []):
            network = model(entry["model"])
            if network is None:
                continue
            settings = {b: _settings(entry["settings"].get(b, {})) for b in BUCKETS}
            ais.append(AI(entry["model"], network, settings))
        models.levels[level] = ais
    if not models.available:
        logger.error("the backup AI model did not load: games against the AI are off")
    return models


_model_set: ModelSet | None = None


def get_model_set() -> ModelSet:
    """The models in `AI_MODELS_DIR` (default `backend/models`), loaded once."""
    global _model_set
    if _model_set is None:
        folder = Path(os.environ.get("AI_MODELS_DIR") or DEFAULT_MODELS_DIR)
        _model_set = load_model_set(folder)
    return _model_set
