"""A training run: iterations of self-play and training, saved to resume.

Each iteration plays games with the current best network, adds their examples
to the replay buffer, trains the network on samples of it (each in a random
board symmetry), and promotes the trained network to best if it passes the gate.
Every `save_every` iterations the run keeps a checkpoint, tagged with the
curriculum stage it was trained in, and overwrites its resume state, which
holds everything needed to continue exactly: networks, optimizer, buffer,
random states and curriculum stage. Every iteration prints one progress line
and appends it as JSON to `progress.jsonl` in the run folder; every
`evaluation.every` iterations the entry also holds the trained network's
results, playing alone, against fixed opponents (see `evaluation`).
"""

import copy
import dataclasses
import json
import time
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch

from ugato_training.buffer import ReplayBuffer
from ugato_training.config import override
from ugato_training.curriculum import Curriculum, CurriculumConfig
from ugato_training.elo import BUCKETS
from ugato_training.gate import Gate, GateConfig, Player
from ugato_training.ladder import ModelPlayer, RandomPlayer
from ugato_training.learner import TrainConfig, collate, make_optimizer, train_step
from ugato_training.network import Network, NetworkConfig
from ugato_training.sampling import SamplingSettings
from ugato_training.selfplay import SearchPlayer, SelfPlayConfig, play_games, pool_games
from ugato_training.evaluation import EvaluationConfig, evaluate, load_opponents

STATE_FILE = "state.pt"
PROGRESS_FILE = "progress.jsonl"
CHECKPOINTS = "checkpoints"
LOADED_CHECKPOINTS = 5  # pool checkpoints kept in memory
# Pool checkpoints play alone, their first marks sampled so games differ.
CHECKPOINT_SAMPLING = SamplingSettings(opening_moves=3, opening_temperature=1.0)


@dataclass(frozen=True)
class RunConfig:
    network: NetworkConfig = field(default_factory=NetworkConfig)
    selfplay: SelfPlayConfig = field(default_factory=SelfPlayConfig)
    train: TrainConfig = field(default_factory=TrainConfig)
    games_per_iteration: int = 64
    # About 3.5 samples per position over its life (64 games add about 4,300
    # positions): at 100 steps and 25,000 positions, about 6, and runs/v2's
    # value head memorized its games.
    train_steps_per_iteration: int = 60
    buffer_examples: int = 50_000  # positions, each stored once
    save_every: int = 10
    # Off (no games): self-play follows the latest network, and the evaluation
    # every `evaluation.every` iterations picks the checkpoint to export.
    gate: GateConfig = field(default_factory=lambda: GateConfig(games=0))
    curriculum: CurriculumConfig = field(default_factory=CurriculumConfig)
    evaluation: EvaluationConfig = field(default_factory=EvaluationConfig)
    seed: int = 0
    device: str = "cpu"


class Run:
    def __init__(self, config: RunConfig, folder: Path) -> None:
        self.config = config
        self.folder = Path(folder)
        self.iteration = 0
        self.stage = 0
        self.stage_started = 0  # the last iteration before the stage began
        self.curriculum = Curriculum(config.curriculum)
        self.generator = torch.Generator().manual_seed(config.seed)
        torch.manual_seed(config.seed)
        self.network = Network(config.network).to(config.device)
        self.best = copy.deepcopy(self.network).eval()
        self.optimizer = make_optimizer(self.network, config.train)
        self.buffer = ReplayBuffer(config.buffer_examples)
        self.gate = Gate(config.gate)
        self.best_iteration = 0  # the iteration whose network is the best
        # Frozen evaluation opponents, the same for the whole run.
        self.opponents = load_opponents(config.evaluation)
        self._checkpoints: dict[Path, Network] = {}  # loaded pool checkpoints

    @classmethod
    def start(cls, config: RunConfig, folder: Path) -> "Run":
        """A new run from random weights."""
        return cls(config, folder)

    @classmethod
    def resume(
        cls, folder: Path, device: str | None = None, changes: dict[str, Any] | None = None
    ) -> "Run":
        """The run saved in `folder`, as it was when it last saved, on
        `device` if given (the hardware may change between sessions), with
        the settings in `changes` changed (as in a JSON config file)."""
        state: dict[str, Any] = torch.load(
            Path(folder) / STATE_FILE, map_location="cpu", weights_only=False
        )
        config = _with_new_settings(state["config"])
        if changes:
            config = override(config, changes)
        if device is not None:
            config = dataclasses.replace(config, device=device)
        run = cls(config, folder)
        run.iteration = state["iteration"]
        run.stage = state["stage"]
        run.stage_started = state["stage_started"]
        run.best_iteration = state["best_iteration"]
        run.network.load_state_dict(state["network"])
        run.best.load_state_dict(state["best"])
        run.optimizer.load_state_dict(state["optimizer"])
        run.buffer.stored.extend(state["buffer"])
        run.generator.set_state(state["generator"])
        torch.set_rng_state(state["torch_rng"])
        return run

    def run(self, iterations: int, deadline: float | None = None) -> None:
        """Run up to `iterations` iterations, and save at the end whatever
        `save_every` is. With a deadline (a `time.monotonic()` value), no
        iteration starts that would likely end after it."""
        ran, longest = 0, 0.0
        for _ in range(iterations):
            started = time.monotonic()
            if deadline is not None and started + longest >= deadline:
                break
            self.iterate()
            ran += 1
            longest = max(longest, time.monotonic() - started)
        if ran and self.iteration % self.config.save_every != 0:
            self.save()

    def iterate(self) -> None:
        started = time.monotonic()
        self.iteration += 1
        stage = self.stage
        games, positions = self._self_play()
        losses = self._train()
        gate_score, promoted = self._gate()
        self._log(
            {
                "iteration": self.iteration,
                "stage": stage,
                "max_size": self.curriculum.max_size(stage),
                "games": games,
                "positions": positions,
                "buffer": len(self.buffer),
                "policy_loss": losses["policy"],
                "value_loss": losses["value"],
                "margin_loss": losses["margin"],
                "gate_score": gate_score,
                "promoted": promoted,
                "best_iteration": self.best_iteration,
                "seconds": round(time.monotonic() - started, 1),
                "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            | self._evaluate_alone()
        )
        if self.iteration % self.config.save_every == 0:
            self.save()
        if self.curriculum.stage_over(self.stage, self.iteration - self.stage_started):
            self.advance_stage()

    def advance_stage(self) -> None:
        """Move on to the next curriculum stage, unless this one is the last."""
        if not self.curriculum.is_final(self.stage):
            self.stage += 1
            self.stage_started = self.iteration

    def _evaluate_alone(self) -> dict[str, Any]:
        """The trained network's results against the fixed opponents, when due."""
        every = self.config.evaluation.every
        if not every or self.iteration % every:
            return {}
        seed = self.config.seed * 1_000_003 + self.iteration
        return {"evaluation": evaluate(self.network, self.config.evaluation, self.opponents, seed)}

    def _log(self, entry: dict[str, Any]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / PROGRESS_FILE).open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
        print(
            f"iteration {entry['iteration']} stage {entry['stage']} (up to "
            f"{entry['max_size']}x{entry['max_size']}): {entry['games']} games, "
            f"{entry['positions']} positions | loss policy {entry['policy_loss']:.3f} "
            f"value {entry['value_loss']:.3f} margin {entry['margin_loss']:.4f} | "
            f"{_gate_text(entry)} "
            f"(best: iteration {entry['best_iteration']}) | {entry['seconds']:.0f}s",
            flush=True,
        )
        for opponent, buckets in entry.get("evaluation", {}).items():
            shares = ", ".join(
                f"{bucket} {result['score_share']:.0%}" for bucket, result in buckets.items()
            )
            print(f"  vs {opponent}: {shares} of points", flush=True)

    def _self_play(self) -> tuple[int, int]:
        sizes = self.curriculum.sample_sizes(
            self.stage, self.config.games_per_iteration, self.generator
        )
        config = self.config.selfplay
        if self.iteration <= config.early_iterations:
            config = dataclasses.replace(config, final_noise=config.early_final_noise)
        opponents = pool_games(len(sizes), config, self.generator, self._pool_player)
        games = play_games(self._player().search_evaluate, sizes, config, self.generator, opponents)
        for game in games:
            for example in game:
                self.buffer.add(example)
        return len(games), sum(len(game) for game in games)

    def _player(self) -> Network:
        """The network that plays self-play (`selfplay.player`), in eval mode."""
        if self.config.selfplay.player == "best":
            return self.best
        if self.config.selfplay.player != "latest":
            raise ValueError(f"unknown self-play player: {self.config.selfplay.player!r}")
        return self.network.eval()

    def _pool_player(self, kind: str) -> Player:
        """A self-play pool opponent: the random player, an earlier checkpoint
        of this run picked uniformly (the random player before the first is
        saved), or the self-play network searching with the full final noise."""
        if kind == "noisy":
            search = dataclasses.replace(self.config.selfplay.search, final_noise=1.0)
            return SearchPlayer(self._player().search_evaluate, search, self.generator)
        saved = sorted((self.folder / CHECKPOINTS).glob("ckpt_*.pt"))
        if kind == "checkpoint" and saved:
            path = saved[int(torch.randint(len(saved), (1,), generator=self.generator))]
            return self._checkpoint_player(path)
        return RandomPlayer(self.generator)

    def _checkpoint_player(self, path: Path) -> Player:
        """A checkpoint playing alone, its network kept loaded for later games
        (the most recently used few)."""
        network = self._checkpoints.pop(path, None)
        if network is None:
            state = torch.load(path, map_location="cpu", weights_only=False)
            network = Network(state["network_config"]).to(self.config.device)
            network.load_state_dict(state["network"])
            network.eval()
        self._checkpoints[path] = network
        while len(self._checkpoints) > LOADED_CHECKPOINTS:
            del self._checkpoints[next(iter(self._checkpoints))]
        settings = dict.fromkeys(BUCKETS, CHECKPOINT_SAMPLING)
        return ModelPlayer(network.evaluate, settings, self.generator)

    def _train(self) -> dict[str, float]:
        """Train, and return the mean of each loss over the steps."""
        steps = self.config.train_steps_per_iteration
        rate = self.config.train.learning_rate_at(self.iteration)
        for group in self.optimizer.param_groups:
            group["lr"] = rate
        totals = dict.fromkeys(("policy", "value", "margin"), 0.0)
        for _ in range(steps):
            batch = collate(self.buffer.sample(self.config.train.batch_size, self.generator))
            result = train_step(self.network, self.optimizer, batch.to(self.config.device), self.config.train)
            for name in totals:
                totals[name] += result[name]
        return {name: total / steps if steps else float("nan") for name, total in totals.items()}

    def _gate(self) -> tuple[float | None, bool]:
        """Promote the trained network if it beats the current best, both
        playing alone; return the gate score and whether it was promoted.
        With no gate games, every trained network becomes the best (score None)."""
        if self.config.gate.games == 0:
            self.best.load_state_dict(self.network.state_dict())
            self.best_iteration = self.iteration
            return None, True
        settings = dict.fromkeys(BUCKETS, self.config.gate.sampling)
        self.network.eval()
        decision = self.gate.decide(
            ModelPlayer(self.network.evaluate, settings, self.generator),
            ModelPlayer(self.best.evaluate, settings, self.generator),
            sizes=self.curriculum.evaluation_sizes(self.stage),
        )
        if decision.promoted:
            self.best.load_state_dict(self.network.state_dict())
            self.best_iteration = self.iteration
        return decision.score, decision.promoted

    def save(self) -> None:
        """Keep a checkpoint of this iteration and overwrite the resume state."""
        checkpoints = self.folder / CHECKPOINTS
        checkpoints.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "iteration": self.iteration,
                "stage": self.stage,
                "final_stage": self.curriculum.is_final(self.stage),
                "network_config": self.config.network,
                "network": self.network.state_dict(),
            },
            checkpoints / f"ckpt_{self.iteration:05d}.pt",
        )
        state = {
            "config": self.config,
            "iteration": self.iteration,
            "stage": self.stage,
            "stage_started": self.stage_started,
            "best_iteration": self.best_iteration,
            "network": self.network.state_dict(),
            "best": self.best.state_dict(),
            "optimizer": self.optimizer.state_dict(),
            "buffer": list(self.buffer),
            "generator": self.generator.get_state(),
            "torch_rng": torch.get_rng_state(),
        }
        # Written next to the old state first, so an interrupted save keeps it.
        partial = self.folder / (STATE_FILE + ".partial")
        torch.save(state, partial)
        partial.replace(self.folder / STATE_FILE)


def _gate_text(entry: dict[str, Any]) -> str:
    if entry["gate_score"] is None:
        return "no gate"
    return f"gate {entry['gate_score']:.0%} {'promoted' if entry['promoted'] else 'kept best'}"


def _with_new_settings[T](config: T) -> T:
    """A config unpickled from an older run, with the default of every setting
    added since, at any depth (unpickling restores only the attributes that
    were saved)."""
    saved = vars(config)
    values = {}
    for f in dataclasses.fields(config):
        if f.name in saved:
            value = saved[f.name]
            values[f.name] = _with_new_settings(value) if dataclasses.is_dataclass(value) else value
        elif f.default_factory is not dataclasses.MISSING:
            values[f.name] = f.default_factory()
        else:
            values[f.name] = f.default
    return type(config)(**values)
