"""The replay buffer: self-play examples kept compact, augmented when sampled.

A stored example packs the 13 cell planes (each 0 or 1) into one 16-bit mask
per cell, keeps each constant plane as one number and the policy as float16:
about 4 KB for a 30x30 position instead of about 90 KB. Each position is
stored once; every sample gets a random symmetry of its board.
"""

from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass

import torch

from ugato_training.encoding import CONSTANTS
from ugato_training.selfplay import Example
from ugato_training.symmetry import symmetries, transform_planes, transform_policy

CELL_PLANES = CONSTANTS.start  # planes 0..12 are per cell, 13..23 constant
_BITS = torch.arange(CELL_PLANES, dtype=torch.int16).view(-1, 1, 1)


@dataclass
class StoredExample:
    cells: torch.Tensor  # int16 [H, W]: bit p is cell plane p
    constants: torch.Tensor  # float32 [11]: planes 13..23
    policy: torch.Tensor  # float16 [H * W]
    has_policy: bool
    value: torch.Tensor  # float32 [6]
    margin: torch.Tensor  # float32 [5]
    mover: int
    final_scores: tuple[int, ...]

    @classmethod
    def pack(cls, example: Example) -> "StoredExample":
        """The compact form of an example of one real board (no padding)."""
        cell_planes = example.planes[:CELL_PLANES]
        if not ((cell_planes == 0) | (cell_planes == 1)).all():
            raise ValueError("cell planes must hold only 0 and 1")
        constants = example.planes[CELL_PLANES:, 0, 0]
        if not torch.equal(example.planes[CELL_PLANES:], constants.view(-1, 1, 1).expand_as(example.planes[CELL_PLANES:])):
            raise ValueError("planes 13 to 23 must be constant over the board")
        cells = (cell_planes.to(torch.int16) << _BITS).sum(dim=0, dtype=torch.int16)
        return cls(
            cells=cells,
            constants=constants.clone(),
            policy=example.policy.to(torch.float16),
            has_policy=example.has_policy,
            value=example.value.clone(),
            margin=example.margin.clone(),
            mover=example.mover,
            final_scores=example.final_scores,
        )

    def unpack(self) -> Example:
        height, width = self.cells.shape
        cell_planes = ((self.cells.unsqueeze(0) >> _BITS) & 1).float()
        constant_planes = self.constants.view(-1, 1, 1).expand(-1, height, width)
        return Example(
            planes=torch.cat([cell_planes, constant_planes]),
            policy=self.policy.float(),
            has_policy=self.has_policy,
            value=self.value,
            margin=self.margin,
            mover=self.mover,
            final_scores=self.final_scores,
        )

    def nbytes(self) -> int:
        tensors = (self.cells, self.constants, self.policy, self.value, self.margin)
        return sum(t.nbytes for t in tensors)


class ReplayBuffer:
    def __init__(self, capacity: int) -> None:
        self.stored: deque[StoredExample] = deque(maxlen=capacity)

    def __len__(self) -> int:
        return len(self.stored)

    def __iter__(self) -> Iterator[StoredExample]:
        return iter(self.stored)

    def add(self, example: Example) -> None:
        self.stored.append(StoredExample.pack(example))

    def sample(self, count: int, generator: torch.Generator) -> list[Example]:
        """`count` examples drawn with replacement, each in a random symmetry."""
        indexes = torch.randint(len(self.stored), (count,), generator=generator).tolist()
        picks = torch.rand(count, generator=generator).tolist()
        samples = []
        for index, pick in zip(indexes, picks):
            example = self.stored[index].unpack()
            _, height, width = example.planes.shape
            options = symmetries(height, width)
            symmetry = options[int(pick * len(options))]
            example.planes = transform_planes(example.planes, symmetry).contiguous()
            example.policy = transform_policy(example.policy, symmetry, height, width)
            samples.append(example)
        return samples
