"""Move sampling with the near-best band, as production plays (`add-play-vs-ai`).

The ladder rates every player with these same rules, so its ratings measure
what production plays.
"""

from dataclasses import dataclass

import torch

# Float rounding must not drop a move that sits exactly on the band's edge.
BAND_TOLERANCE = 1e-6


def band_moves(
    probabilities: torch.Tensor, legal: torch.Tensor, band: float
) -> torch.Tensor:
    """bool, same shape: the legal moves whose probability is at least `band`
    times the best legal probability (along the last dimension)."""
    legal_probabilities = torch.where(legal, probabilities, -1.0)
    best = legal_probabilities.max(dim=-1, keepdim=True).values
    threshold = band * best * (1 - BAND_TOLERANCE)
    return legal & (probabilities >= threshold)


@dataclass(frozen=True)
class SamplingSettings:
    """How a level samples its moves on one board-size bucket."""

    opening_moves: int = 0  # own marks sampled with the opening temperature
    opening_temperature: float = 1.0
    band: float = 1.0  # after the opening: keep moves >= band * best
    temperature: float = 0.0  # among the band; 0 is uniform among it


def sample_move(
    probabilities: torch.Tensor,
    legal: torch.Tensor,
    settings: SamplingSettings,
    opening: bool,
    generator: torch.Generator,
) -> int:
    """The index of the move to play, from [N] probabilities and legal flags."""
    if opening:
        allowed, temperature = legal, settings.opening_temperature
    else:
        allowed = band_moves(probabilities, legal, settings.band)
        temperature = settings.temperature
    if temperature > 0:
        weights = torch.where(allowed, probabilities.clamp(min=0), 0.0) ** (1 / temperature)
    elif opening:  # a cold opening plays its best move
        weights = torch.zeros_like(probabilities)
        weights[torch.where(allowed, probabilities, -1.0).argmax()] = 1.0
    else:  # uniform among the band
        weights = allowed.float()
    if weights.sum() <= 0:
        weights = allowed.float()
    return int(torch.multinomial(weights.double(), 1, generator=generator))
