"""Self-play games and the training examples they leave.

The trained network plays through Gumbel search, against itself or, in a
share of the games, against an opponent from a pool (the random player,
earlier checkpoints, the network with the published full final noise), so it
meets the unusual moves weak players make. Only the positions where the
trained network moves become examples. Exploration comes from the search's
Gumbel noise and, in each game's first moves, from sampling the move from the
improved policy; both are training settings only.
"""

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field

import torch

from ugato_training.encoding import MAX_SEATS, encode_games
from ugato_training.engine import Games
from ugato_training.gate import Player
from ugato_training.search import Evaluator, SearchConfig, gumbel_search

DRAW = MAX_SEATS  # index of the draw in the value output


@dataclass(frozen=True)
class SelfPlayConfig:
    search: SearchConfig = field(default_factory=SearchConfig)
    # Final-pick noise of self-play, in place of the search's own. 0, the
    # search's strongest: the sampled opening marks vary the games instead.
    # (runs/v2 played with 0.25, which also decided many chosen-move targets:
    # with 16 simulations, halving ends on one action, ranked with the noise.)
    final_noise: float = 0.0
    # A run's first iterations may play with a larger noise instead. Off: the
    # sampled opening marks keep the games varied (runs/v2 played its first
    # 150 iterations with the full noise 1.0).
    early_final_noise: float = 1.0
    early_iterations: int = 0
    # Marks per game sampled from the improved policy. With none, the games of
    # runs/v2 on chosen-move targets became so alike that the value loss fell
    # from 0.66 to 0.16 in 40 iterations: the value head memorized them.
    opening_moves: int = 8
    opening_temperature: float = 1.0
    pool_share: float = 0.25  # share of games against a pool opponent
    pool: tuple[str, ...] = ("random", "checkpoint", "noisy")  # equal weight
    # Share of games that start from random legal marks of both players
    # (`random_start_fill` of the board's cells), which are not examples.
    random_start_share: float = 0.0
    random_start_fill: float = 0.2
    # The network that plays self-play and the noisy pool opponent: "latest",
    # the one being trained, or "best", the gate's. With "best", runs/v2's gate
    # kept iteration 23's network playing for 100 iterations, so the games,
    # and what the network learned from them, stopped changing.
    player: str = "latest"
    # The policy target: "chosen", one-hot on the search's choice (not the
    # opening's sampled mark), or
    # "improved", the search's improved policy over every cell. The improved
    # policy stayed close to the flat prior and two searches of one position
    # rarely agreed on it, while the chosen move beat the network alone 75%
    # (16 simulations); a network trained on the chosen move beat its start
    # 60%, against 52% with the improved policy on the same games.
    policy_target: str = "chosen"


@dataclass(frozen=True)
class PoolGame:
    """A game against a pool opponent, and the trained network's seat in it."""

    opponent: Player
    seat: int


class SearchPlayer:
    """A network that picks its moves with Gumbel search."""

    def __init__(self, evaluator: Evaluator, config: SearchConfig, generator: torch.Generator) -> None:
        self.evaluator = evaluator
        self.config = config
        self.generator = generator

    def __call__(self, games: Games) -> torch.Tensor:
        return gumbel_search(games, self.evaluator, self.config, self.generator).action


def pool_games(
    count: int,
    config: SelfPlayConfig,
    generator: torch.Generator,
    player: Callable[[str], Player],
) -> list[PoolGame | None]:
    """For each of `count` games, its pool opponent, or None for a game of
    the network against itself. The last `pool_share` of the games are pool
    games, the trained network moving first in every other one; each picks
    its opponent's kind uniformly from `config.pool` and gets its player from
    `player(kind)`."""
    pooled = int(config.pool_share * count + 0.5)
    games: list[PoolGame | None] = [None] * (count - pooled)
    for index in range(pooled):
        kind = config.pool[int(torch.randint(len(config.pool), (1,), generator=generator))]
        games.append(PoolGame(player(kind), seat=index % 2))
    return games


@dataclass
class Example:
    planes: torch.Tensor  # [24, H, W], seen by the mover
    policy: torch.Tensor  # [H * W] improved policy; zeros in a choose phase
    has_policy: bool  # False in a choose phase: the policy head is not trained
    value: torch.Tensor  # [6] one-hot final result, seen by the mover
    # [5] each seat's final points minus the best other seat's, seen by the mover
    margin: torch.Tensor
    mover: int  # turn-order seat
    final_scores: tuple[int, ...]


def play_games(
    evaluator: Evaluator,
    sizes: list[tuple[int, int]],
    config: SelfPlayConfig,
    generator: torch.Generator,
    opponents: list[PoolGame | None] | None = None,
) -> list[list[Example]]:
    """Play one 1 vs 1 game per (height, width), all at once, to the end:
    the network against itself, or against the pool opponent given for the
    game. Only the network's turns are recorded."""
    search = dataclasses.replace(config.search, final_noise=config.final_noise)
    states = [Games.new([size], num_players=2) for size in sizes]
    opponents = opponents or [None] * len(sizes)
    records: list[list[tuple[torch.Tensor, torch.Tensor, bool, int]]] = [[] for _ in sizes]
    marks_played = [0] * len(sizes)
    for state in states[: int(config.random_start_share * len(sizes) + 0.5)]:
        _random_start(state, config.random_start_fill, generator)

    while not all(state.done[0] for state in states):
        waiting = [i for i, state in enumerate(states) if not state.done[0]]
        opponent_turns = [
            i for i in waiting
            if opponents[i] is not None and int(states[i].current[0]) != opponents[i].seat
        ]
        _play_opponents(states, opponents, opponent_turns)
        active = [i for i in waiting if i not in opponent_turns]
        if not active:
            continue
        batch = Games.cat([states[i] for i in active])
        planes = encode_games(batch)
        result = gumbel_search(batch, evaluator, search, generator)
        choosing = batch.choosing.clone()
        actions = result.action.clone()  # the moves played
        for row, i in enumerate(active):
            height, width = states[i].board_size(0)
            mover = int(batch.current[row])
            if choosing[row]:
                policy = torch.zeros(height * width)
            else:
                if marks_played[i] < config.opening_moves:
                    actions[row] = _sample(result.policy[row], config, generator)
                marks_played[i] += 1
                target = _policy_target(result.policy[row], int(result.action[row]), config)
                grid = target.view(batch.owner.shape[1], batch.width)
                policy = grid[:height, :width].reshape(-1)
            records[i].append(
                (planes[row, :, :height, :width].cpu(), policy, not bool(choosing[row]), mover)
            )
        device = batch.owner.device
        batch.mark(actions.to(device), active=~choosing)
        batch.choose(actions.to(device), active=choosing)
        for row, i in enumerate(active):
            states[i] = batch.select(row)

    return [_examples(record, state) for record, state in zip(records, states)]


def _random_start(state: Games, fill: float, generator: torch.Generator) -> None:
    """Random legal marks of both players in turn, under the normal rules,
    until `fill` of the cells are marked; a choose phase picks at random."""
    height, width = state.board_size(0)
    marks = int(fill * height * width)
    # The last mark may leave a choice to make: it is made too.
    while not state.done[0] and (marks > 0 or state.choosing[0]):
        if state.choosing[0]:
            count = int(state.pending[0].sum())
            state.choose(int(torch.randint(count, (1,), generator=generator)))
        else:
            legal = state.legal_marks()[0].double()
            state.mark(int(torch.multinomial(legal, 1, generator=generator)))
            marks -= 1


def _play_opponents(
    states: list[Games], opponents: list[PoolGame | None], indexes: list[int]
) -> None:
    """Each pool opponent moves in its games among `indexes`, all at once."""
    by_opponent: dict[int, list[int]] = {}
    for i in indexes:
        by_opponent.setdefault(id(opponents[i].opponent), []).append(i)
    for group in by_opponent.values():
        part = Games.cat([states[i] for i in group])
        actions = opponents[group[0]].opponent(part)
        for row, i in enumerate(group):
            action = int(actions[row])
            if part.choosing[row]:
                states[i].choose(action)
            else:
                states[i].mark(states[i].cell_index(*divmod(action, part.width)))


def _policy_target(improved: torch.Tensor, action: int, config: SelfPlayConfig) -> torch.Tensor:
    """The policy target of a mark, in the batch's layout."""
    if config.policy_target == "improved":
        return improved
    if config.policy_target != "chosen":
        raise ValueError(f"unknown policy target: {config.policy_target!r}")
    chosen = torch.zeros_like(improved)
    chosen[action] = 1.0
    return chosen


def _sample(policy: torch.Tensor, config: SelfPlayConfig, generator: torch.Generator) -> int:
    weights = policy.clamp(min=0) ** (1 / config.opening_temperature)
    return int(torch.multinomial(weights, 1, generator=generator))


def _examples(
    record: list[tuple[torch.Tensor, torch.Tensor, bool, int]], state: Games
) -> list[Example]:
    scores = tuple(int(s) for s in state.scores[0])
    winners = state.winners()[0].tolist()
    players = len(scores)
    examples = []
    for planes, policy, has_policy, mover in record:
        value = torch.zeros(MAX_SEATS + 1)
        if sum(winners) == 1:
            value[(winners.index(True) - mover) % players] = 1
        else:
            value[DRAW] = 1
        margin = torch.zeros(MAX_SEATS)
        for relative in range(players):
            seat = (mover + relative) % players
            best_other = max(s for other, s in enumerate(scores) if other != seat)
            margin[relative] = scores[seat] - best_other
        examples.append(Example(planes, policy, has_policy, value, margin, mover, scores))
    return examples

