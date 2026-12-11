"""The policy, value and score-margin network.

Fully convolutional with global pooling, so one network plays every board size.
The on-board plane masks every layer and the pooling, so a game padded into a
larger batch gives the same outputs as alone (in eval mode).
"""

from dataclasses import dataclass
from typing import NamedTuple

import torch
from torch import nn

from ugato_training.encoding import MAX_SEATS, ON_BOARD_PLANE, PLANES

VALUE_OUTPUTS = MAX_SEATS + 1  # a win for each seat, then a draw


@dataclass(frozen=True)
class NetworkConfig:
    blocks: int = 6
    channels: int = 32
    head_hidden: int = 64


class NetworkOutput(NamedTuple):
    policy_logits: torch.Tensor  # [B, H * W], not masked
    value_logits: torch.Tensor  # [B, 6]
    score_margin: torch.Tensor  # [B, 5], a training signal only

    @property
    def value(self) -> torch.Tensor:
        """[B, 6] probabilities: seat 0..4 wins, then a draw."""
        return self.value_logits.softmax(dim=1)


class ResidualBlock(nn.Module):
    def __init__(self, channels: int) -> None:
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, 3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, 3, padding=1, bias=False)
        self.bn2 = nn.BatchNorm2d(channels)

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        y = torch.relu(self.bn1(self.conv1(x))) * mask
        y = self.bn2(self.conv2(y))
        return torch.relu(x + y) * mask


class Network(nn.Module):
    def __init__(self, config: NetworkConfig) -> None:
        super().__init__()
        self.config = config
        c = config.channels
        self.stem = nn.Conv2d(len(PLANES), c, 3, padding=1, bias=False)
        self.stem_bn = nn.BatchNorm2d(c)
        self.blocks = nn.ModuleList(ResidualBlock(c) for _ in range(config.blocks))
        self.policy_head = nn.Conv2d(c, 1, 1)
        self.value_head = self._mlp(2 * c, config.head_hidden, VALUE_OUTPUTS)
        self.margin_head = self._mlp(2 * c, config.head_hidden, MAX_SEATS)

    @staticmethod
    def _mlp(inputs: int, hidden: int, outputs: int) -> nn.Sequential:
        return nn.Sequential(nn.Linear(inputs, hidden), nn.ReLU(), nn.Linear(hidden, outputs))

    def parameter_count(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def exported_parameter_count(self) -> int:
        """Parameters of the exported model, which drops the score-margin head."""
        return self.parameter_count() - sum(p.numel() for p in self.margin_head.parameters())

    @torch.no_grad()
    def evaluate(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """The search's evaluator: (policy_logits, value) without gradients.
        The caller puts the network in eval mode."""
        out = self(planes.to(next(self.parameters()).device))
        return out.policy_logits, out.value

    @torch.no_grad()
    def search_evaluate(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """`evaluate` and the score margin, for a search that values points
        (`SearchConfig.score_weight`). Training only: the export drops the
        margin head."""
        out = self(planes.to(next(self.parameters()).device))
        return out.policy_logits, out.value, out.score_margin

    def forward(self, board: torch.Tensor) -> NetworkOutput:
        mask = board[:, ON_BOARD_PLANE : ON_BOARD_PLANE + 1]
        x = torch.relu(self.stem_bn(self.stem(board))) * mask
        for block in self.blocks:
            x = block(x, mask)
        policy_logits = self.policy_head(x).flatten(1)
        pooled = self._pool(x, mask)
        return NetworkOutput(
            policy_logits=policy_logits,
            value_logits=self.value_head(pooled),
            score_margin=self.margin_head(pooled),
        )

    @staticmethod
    def _pool(x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        """[B, 2C]: the mean and the max of each channel over the real board."""
        area = mask.sum(dim=(2, 3))
        mean = x.sum(dim=(2, 3)) / area
        # Activations are >= 0 after the ReLU and 0 off the board, so the plain
        # max equals the max over the board.
        peak = x.amax(dim=(2, 3))
        return torch.cat([mean, peak], dim=1)
