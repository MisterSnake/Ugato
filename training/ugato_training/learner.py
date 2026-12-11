"""The training step: policy, value and score-margin losses."""

from dataclasses import dataclass

import torch
import torch.nn.functional as F

from ugato_training.encoding import EMPTY_PLANE
from ugato_training.network import Network
from ugato_training.selfplay import Example


@dataclass(frozen=True)
class TrainConfig:
    learning_rate: float = 1e-3
    weight_decay: float = 1e-4
    batch_size: int = 256
    # Weighted 1.0, the margin in points steered the shared trunk and early
    # training got worse; 0.1 still trains the margin head.
    margin_weight: float = 0.1
    # (iteration, learning rate) pairs: from each iteration on, the run trains
    # with that rate instead of `learning_rate`.
    learning_rate_drops: tuple[tuple[int, float], ...] = ()

    def learning_rate_at(self, iteration: int) -> float:
        rate = self.learning_rate
        for start, value in sorted(self.learning_rate_drops):
            if iteration >= start:
                rate = value
        return rate


@dataclass
class Batch:
    planes: torch.Tensor  # [N, 24, H, W], padded to the largest board
    policy: torch.Tensor  # [N, H * W], in the padded layout
    has_policy: torch.Tensor  # bool [N]
    value: torch.Tensor  # [N, 6]
    margin: torch.Tensor  # [N, 5]

    def to(self, device: torch.device | str) -> "Batch":
        return Batch(*(getattr(self, name).to(device) for name in self.__dataclass_fields__))


def collate(examples: list[Example]) -> Batch:
    """One batch of examples, the boards padded to the largest (the padding is
    off the board in every plane)."""
    height = max(e.planes.shape[1] for e in examples)
    width = max(e.planes.shape[2] for e in examples)

    def pad(grid: torch.Tensor) -> torch.Tensor:
        return F.pad(grid, (0, width - grid.shape[-1], 0, height - grid.shape[-2]))

    return Batch(
        planes=torch.stack([pad(e.planes) for e in examples]),
        policy=torch.stack(
            [pad(e.policy.view(*e.planes.shape[1:])).reshape(-1) for e in examples]
        ),
        has_policy=torch.tensor([e.has_policy for e in examples]),
        value=torch.stack([e.value for e in examples]),
        margin=torch.stack([e.margin for e in examples]),
    )


def losses(network: Network, batch: Batch, config: TrainConfig) -> dict[str, torch.Tensor]:
    out = network(batch.planes)
    legal = batch.planes[:, EMPTY_PLANE].flatten(1) > 0
    # A choose phase on a full board has no empty cell; its policy is unused.
    legal = legal | ~legal.any(dim=1, keepdim=True)
    log_policy = out.policy_logits.masked_fill(~legal, float("-inf")).log_softmax(dim=1)
    cross = -(batch.policy * torch.where(legal, log_policy, 0.0)).sum(dim=1)
    has_policy = batch.has_policy.float()
    policy = (cross * has_policy).sum() / has_policy.sum().clamp(min=1)
    value = -(batch.value * out.value_logits.log_softmax(dim=1)).sum(dim=1).mean()
    # Margins are in points: Huber keeps the large ones of big boards from
    # dominating the loss.
    margin = F.huber_loss(out.score_margin, batch.margin, delta=1.0)
    total = policy + value + config.margin_weight * margin
    return {"policy": policy, "value": value, "margin": margin, "total": total}


def make_optimizer(network: Network, config: TrainConfig) -> torch.optim.Optimizer:
    return torch.optim.AdamW(
        network.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )


def train_step(
    network: Network, optimizer: torch.optim.Optimizer, batch: Batch, config: TrainConfig
) -> dict[str, float]:
    network.train()
    optimizer.zero_grad()
    result = losses(network, batch, config)
    result["total"].backward()
    optimizer.step()
    return {name: value.item() for name, value in result.items()}
