"""The curriculum over board size: small boards first, then wider ranges.

Each stage raises the largest board size. Half of a later stage's games use
the sizes it adds, the other half the sizes of the earlier stages, so small
boards keep being played. A stage ends after its iteration budget, or by hand
when the evaluation of the network alone shows it has stopped improving.
"""

from dataclasses import dataclass

import torch

MIN_SIZE = 8


@dataclass(frozen=True)
class CurriculumConfig:
    # Larger boards are evaluated, not trained: the network carries what it
    # learns on small boards over to them.
    max_sizes: tuple[int, ...] = (10, 12, 16)
    # Iterations of each stage but the last; None ends stages only by hand.
    stage_iterations: tuple[int, ...] | None = None
    new_share: float = 0.5  # share of a stage's games on the sizes it adds


class Curriculum:
    def __init__(self, config: CurriculumConfig) -> None:
        self.config = config

    @property
    def stages(self) -> int:
        return len(self.config.max_sizes)

    def max_size(self, stage: int) -> int:
        return self.config.max_sizes[stage]

    def is_final(self, stage: int) -> bool:
        return stage == self.stages - 1

    def stage_over(self, stage: int, iterations_in_stage: int) -> bool:
        """Whether the stage has used its iteration budget."""
        budget = self.config.stage_iterations
        return budget is not None and not self.is_final(stage) and iterations_in_stage >= budget[stage]

    def sample_sizes(
        self, stage: int, count: int, generator: torch.Generator
    ) -> list[tuple[int, int]]:
        """(height, width) of `count` games, width >= height."""
        top = self.max_size(stage)
        previous = self.max_size(stage - 1) if stage > 0 else MIN_SIZE - 1
        draws = torch.rand(count, 3, generator=generator).tolist()
        sizes = []
        for new_draw, width_draw, height_draw in draws:
            if stage > 0 and new_draw >= self.config.new_share:
                low, high = MIN_SIZE, previous
            else:
                low, high = previous + 1, top
            width = low + int(width_draw * (high - low + 1))
            height = MIN_SIZE + int(height_draw * (width - MIN_SIZE + 1))
            sizes.append((height, width))
        return sizes

    def evaluation_sizes(self, stage: int) -> list[tuple[int, int]]:
        """The boards of a gate match: the smallest, the largest, and the
        rectangle between them."""
        top = self.max_size(stage)
        if top == MIN_SIZE:
            return [(MIN_SIZE, MIN_SIZE)]
        return [(MIN_SIZE, MIN_SIZE), (MIN_SIZE, top), (top, top)]
