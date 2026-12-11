"""Gumbel AlphaZero search (Danihelka et al., 2022) over the tensor engine.

At the root, Gumbel noise picks the actions to consider and sequential halving
spends the simulations on them; below the root, nodes follow the improved
policy deterministically. `final_noise` scales the noise when halving and
picking the action to play: 1 is the published method (the action is a sample
of the improved policy), 0 always plays the best considered action, and a small
value only breaks near ties, so games still differ. The search returns the improved policy, the
training target of the policy head.

The tree statistics live in Python per game; the positions reached by each
simulation are stepped and evaluated in one batch across all games.
"""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
import torch

from ugato_training.encoding import encode_games
from ugato_training.engine import PLACEMENTS, Games

# planes [B, 24, H, W] -> (policy_logits [B, H * W], value [B, 6]), and
# optionally a third output, score_margin [B, 5] (`Network.search_evaluate`).
Evaluator = Callable[[torch.Tensor], tuple[torch.Tensor, ...]]


@dataclass(frozen=True)
class SearchConfig:
    simulations: int = 16
    considered: int = 8  # actions sampled at the root
    c_visit: float = 50.0
    # 1.0: at 0.1, sigma barely moved the logits and the search stopped
    # improving on its network (runs/v4: 48% against the same network alone,
    # 112 draws in 120 games, against 64% at 1.0).
    c_scale: float = 1.0
    # Rescale the completed Q of a node to [0, 1] by its own min and max before
    # sigma (mctx's `rescale_values`). Off: it stretches tiny Q differences to
    # full scale, and runs/v3 with it on stayed flat.
    rescale_q: bool = False
    # Scale of the Gumbel noise in the action played. 0 measured strongest,
    # and games still differ: the considered actions keep their full noise.
    final_noise: float = 0.0
    # Weight of the point margin in a position's value (KataGo's score
    # utility): (win value + w * tanh(margin / score_scale)) / (1 + w), so the
    # value stays in [-1, 1]. With win/draw/loss alone, runs/v4's self-play
    # drew 43 games in 48: every move had a value near 0 and the search
    # stopped improving on the network. The margin comes from the evaluator's
    # third output (none: weight 0) or, at the end, from the real scores.
    score_weight: float = 0.5
    score_scale: float = 2.0  # points


@dataclass
class SearchResult:
    policy: torch.Tensor  # [B, H * W]: improved policy of games in the mark phase
    choice_policy: torch.Tensor  # [B, PLACEMENTS]: over candidates, in order
    action: torch.Tensor  # [B]: cell (batch layout) to mark, or candidate to choose
    root_visits: torch.Tensor  # [B]


def seat_values(value: np.ndarray, mover: int, players: int) -> np.ndarray:
    """[P] values in [-1, 1] by turn-order seat, from a [6] value output seen
    by `mover`: a seat's win probability minus the others' win probability."""
    wins = np.array([value[(seat - mover) % players] for seat in range(players)])
    return 2 * wins - wins.sum()


def terminal_values(state: Games, config: SearchConfig | None = None) -> np.ndarray:
    """[P] the real result: 1 for a sole winner, 0 for tied winners, -1 for
    the others, mixed with the real point margins by `config.score_weight`."""
    winners = state.winners()[0].cpu().numpy()
    if winners.sum() == 1:
        values = np.where(winners, 1.0, -1.0)
    else:
        values = np.where(winners, 0.0, -1.0)
    if config is None or not config.score_weight:
        return values
    scores = state.scores[0].cpu().numpy().astype(np.float64)
    margins = np.array([
        scores[seat] - max(np.delete(scores, seat)) for seat in range(len(scores))
    ])
    return _with_margins(values, margins, config)


def seat_margins(margin: np.ndarray, mover: int, players: int) -> np.ndarray:
    """[P] point margins by turn-order seat, from a [5] margin output seen by
    `mover` (index r is seat mover + r)."""
    return np.array([margin[(seat - mover) % players] for seat in range(players)])


def _with_margins(values: np.ndarray, margins: np.ndarray, config: SearchConfig) -> np.ndarray:
    weight = config.score_weight
    return (values + weight * np.tanh(margins / config.score_scale)) / (1 + weight)


class Node:
    def __init__(self, state: Games, logits: np.ndarray | None, values: np.ndarray) -> None:
        self.state = state  # one game, cropped to its board
        self.mover = int(state.current[0])
        self.terminal = bool(state.done[0])
        self.choosing = bool(state.choosing[0])
        self.values = values
        if self.terminal:
            self.actions = np.zeros(0, dtype=np.int64)
        elif self.choosing:
            self.actions = np.arange(int(state.pending[0].sum()))
        else:
            self.actions = state.legal_marks()[0].nonzero().flatten().cpu().numpy()
        if self.choosing or logits is None:
            # The policy head does not rank candidate Us: a uniform prior.
            self.logits = np.zeros(len(self.actions))
        else:
            self.logits = logits[self.actions].astype(np.float64)
        self.visits = np.zeros(len(self.actions))
        self.value_sum = np.zeros(len(self.actions))
        self.children: dict[int, Node] = {}

    @property
    def value(self) -> float:
        """The network's value of this node for its mover."""
        return float(self.values[self.mover])

    def q(self) -> np.ndarray:
        return np.divide(
            self.value_sum, self.visits, out=np.zeros_like(self.value_sum), where=self.visits > 0
        )

    def completed_q(self) -> np.ndarray:
        """Q of visited actions; the mixed value estimate for the others."""
        visited = self.visits > 0
        total = self.visits.sum()
        if total == 0:
            mixed = self.value
        else:
            prior = _softmax(self.logits)
            weight = prior[visited].sum()
            mixed_q = (prior[visited] * self.q()[visited]).sum() / weight
            mixed = (self.value + total * mixed_q) / (1 + total)
        return np.where(visited, self.q(), mixed)

    def sigma(self, q: np.ndarray, config: SearchConfig) -> np.ndarray:
        """The monotone transform of the completed Q (in [-1, 1]) added to the
        logits: rescaled to [0, 1] by the node's own range when
        `config.rescale_q`, by the fixed range otherwise."""
        scale = (config.c_visit + self.visits.max(initial=0)) * config.c_scale
        if config.rescale_q:
            low, high = q.min(initial=np.inf), q.max(initial=-np.inf)
            return scale * (q - low) / max(high - low, 1e-8)
        return scale * (q + 1) / 2

    def improved_policy(self, config: SearchConfig) -> np.ndarray:
        return _softmax(self.logits + self.sigma(self.completed_q(), config))

    def select(self, config: SearchConfig) -> int:
        """The action to follow below the root."""
        pressure = self.visits / (1 + self.visits.sum())
        return int(np.argmax(self.improved_policy(config) - pressure))


class RootPlan:
    """Sequential halving over the root's sampled actions."""

    def __init__(self, root: Node, config: SearchConfig, generator: torch.Generator) -> None:
        self.root = root
        self.config = config
        uniform = torch.rand(len(root.actions), generator=generator, dtype=torch.float64)
        self.gumbel = (-torch.log(-torch.log(uniform.clamp(min=1e-300)))).numpy()
        count = min(config.considered, len(root.actions), config.simulations)
        self.remaining = list(np.argsort(-(self.gumbel + root.logits), kind="stable")[:count])

    def _score(self, action: int) -> float:
        root = self.root
        sigma = root.sigma(root.completed_q(), self.config)
        noise = self.config.final_noise * self.gumbel[action]
        return noise + root.logits[action] + sigma[action]

    def actions(self) -> Iterator[int]:
        """The root action of each simulation, exactly `simulations` of them."""
        budget = self.config.simulations
        phases = max(1, math.ceil(math.log2(len(self.remaining))))
        for _ in range(phases):
            per_action = max(1, budget // (phases * len(self.remaining)))
            for _ in range(per_action):
                for action in self.remaining:
                    if budget == 0:
                        return
                    budget -= 1
                    yield int(action)
            if len(self.remaining) > 1:
                ranked = sorted(self.remaining, key=self._score, reverse=True)
                self.remaining = ranked[: math.ceil(len(ranked) / 2)]
        while budget > 0:
            for action in self.remaining:
                if budget == 0:
                    return
                budget -= 1
                yield int(action)

    def chosen(self) -> int:
        return int(max(self.remaining, key=self._score))


def gumbel_search(
    games: Games, evaluator: Evaluator, config: SearchConfig, generator: torch.Generator
) -> SearchResult:
    """Search every game of the batch; none may be over."""
    states = [games.select(index) for index in range(games.batch_size)]
    roots = _expand(states, evaluator, config)
    plans = [RootPlan(root, config, generator) for root in roots]
    schedules = [plan.actions() for plan in plans]

    for _ in range(config.simulations):
        leaves = []
        for root, schedule in zip(roots, schedules):
            action = next(schedule, None)
            if action is None:
                continue
            path, node = [(root, action)], root
            while action in node.children and not node.children[action].terminal:
                node = node.children[action]
                action = node.select(config)
                path.append((node, action))
            if action in node.children:  # a terminal position, already known
                _backup(path, node.children[action].values)
            else:
                leaves.append((path, node, action))
        if leaves:
            _grow(leaves, evaluator, config)

    return _result(games, roots, plans, config)


def _expand(states: list[Games], evaluator: Evaluator, config: SearchConfig) -> list[Node]:
    """Nodes for positions, the network evaluating those not over."""
    nodes: list[Node | None] = [None] * len(states)
    open_ = [i for i, state in enumerate(states) if not state.done[0]]
    for i, state in enumerate(states):
        if state.done[0]:
            nodes[i] = Node(state, None, terminal_values(state, config))
    if open_:
        batch = Games.cat([states[i] for i in open_])
        with torch.no_grad():
            outputs = evaluator(encode_games(batch))
        logits, value = outputs[0].float().cpu().numpy(), outputs[1].float().cpu().numpy()
        margin = outputs[2].float().cpu().numpy() if len(outputs) > 2 else None
        for row, i in enumerate(open_):
            state = states[i]
            height, width = state.board_size(0)
            cell_logits = logits[row].reshape(batch.owner.shape[1], batch.width)
            cell_logits = cell_logits[:height, :width].reshape(-1)
            mover, players = int(state.current[0]), state.num_players
            values = seat_values(value[row], mover, players)
            if margin is not None and config.score_weight:
                margins = seat_margins(margin[row], mover, players)
                values = _with_margins(values, margins, config)
            nodes[i] = Node(state, cell_logits, values)
    return nodes


def _grow(leaves: list[tuple[list, Node, int]], evaluator: Evaluator, config: SearchConfig) -> None:
    """Play each leaf's action, evaluate the new positions and back them up."""
    batch = Games.cat([node.state for _, node, _ in leaves])
    marks = torch.zeros(len(leaves), dtype=torch.int64)
    choices = torch.zeros(len(leaves), dtype=torch.int64)
    for row, (_, node, action) in enumerate(leaves):
        if node.choosing:
            choices[row] = int(node.actions[action])
        else:
            cell_row, cell_col = divmod(int(node.actions[action]), node.state.width)
            marks[row] = batch.cell_index(cell_row, cell_col)
    choosing = batch.choosing.clone()
    device = batch.owner.device
    batch.mark(marks.to(device), active=~choosing)
    batch.choose(choices.to(device), active=choosing)
    children = _expand([batch.select(row) for row in range(len(leaves))], evaluator, config)
    for (path, node, action), child in zip(leaves, children):
        node.children[action] = child
        _backup(path, child.values)


def _backup(path: list[tuple[Node, int]], values: np.ndarray) -> None:
    for node, action in path:
        node.visits[action] += 1
        node.value_sum[action] += values[node.mover]


def _result(
    games: Games, roots: list[Node], plans: list[RootPlan], config: SearchConfig
) -> SearchResult:
    batch = games.batch_size
    policy = torch.zeros(batch, games.owner.shape[1] * games.width)
    choice_policy = torch.zeros(batch, PLACEMENTS)
    action = torch.zeros(batch, dtype=torch.int64)
    for index, (root, plan) in enumerate(zip(roots, plans)):
        improved = torch.from_numpy(root.improved_policy(config)).float()
        chosen = plan.chosen()
        if root.choosing:
            choice_policy[index, : len(improved)] = improved
            action[index] = int(root.actions[chosen])
        else:
            cells = [
                games.cell_index(*divmod(int(cell), root.state.width))
                for cell in root.actions
            ]
            policy[index, cells] = improved
            action[index] = cells[chosen]
    visits = torch.tensor([root.visits.sum() for root in roots], dtype=torch.int64)
    return SearchResult(policy, choice_policy, action, visits)


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = np.exp(logits - logits.max(initial=-np.inf))
    return shifted / shifted.sum()
