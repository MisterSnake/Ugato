"""Move sampling with the near-best band, as the training pipeline's ladder rated it.

Both run the shared sampling fixtures, so the ratings measure what is played.
"""

from dataclasses import dataclass
from random import Random

import numpy as np

# Float rounding must not drop a move that sits exactly on the band's edge.
BAND_TOLERANCE = 1e-6


@dataclass(frozen=True)
class SamplingSettings:
    """How an AI samples its moves on one board-size bucket."""

    opening_moves: int = 0  # own marks sampled with the opening temperature
    opening_temperature: float = 1.0
    band: float = 1.0  # after the opening: keep moves >= band * best
    temperature: float = 0.0  # among the band; 0 is uniform among it


def band_moves(probabilities: np.ndarray, legal: np.ndarray, band: float) -> np.ndarray:
    """bool, same shape: the legal moves whose probability is at least `band`
    times the best legal probability."""
    best = np.where(legal, probabilities, -1.0).max()
    threshold = band * best * (1 - BAND_TOLERANCE)
    return legal & (probabilities >= threshold)


def sample_move(
    probabilities: np.ndarray,
    legal: np.ndarray,
    settings: SamplingSettings,
    opening: bool,
    rng: Random,
) -> int:
    """The index of the move to play, from [N] probabilities and legal flags."""
    if opening:
        allowed, temperature = legal, settings.opening_temperature
    else:
        allowed = band_moves(probabilities, legal, settings.band)
        temperature = settings.temperature
    if temperature > 0:
        weights = np.where(allowed, np.clip(probabilities, 0, None), 0.0) ** (
            1 / temperature
        )
    elif opening:  # a cold opening plays its best move
        weights = np.zeros_like(probabilities, dtype=np.float64)
        weights[np.where(allowed, probabilities, -1.0).argmax()] = 1.0
    else:  # uniform among the band
        weights = allowed.astype(np.float64)
    if not np.isfinite(weights).all() or weights.sum() <= 0:
        weights = allowed.astype(np.float64)
    indexes = np.flatnonzero(weights > 0)
    return int(rng.choices(indexes.tolist(), weights=weights[indexes].tolist())[0])


def softmax(logits: np.ndarray, legal: np.ndarray) -> np.ndarray:
    """Probabilities over the legal entries; 0 elsewhere."""
    masked = np.where(legal, logits.astype(np.float64), -np.inf)
    shifted = np.exp(masked - masked.max())
    return shifted / shifted.sum()
