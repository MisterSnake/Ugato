"""Training runs: iterations, save and resume."""

import copy
import dataclasses
import json
from pathlib import Path

import torch

from tests.test_gate import known_strength
from ugato_training import run as run_module
from ugato_training import search as search_module
from ugato_training import selfplay as selfplay_module
from ugato_training.buffer import ReplayBuffer, StoredExample
from ugato_training.curriculum import CurriculumConfig
from ugato_training.elo import BUCKETS
from ugato_training.gate import Gate, GateConfig, play_match
from ugato_training.engine import Games
from ugato_training.ladder import ModelPlayer, RandomPlayer
from ugato_training.sampling import SamplingSettings
from ugato_training.learner import TrainConfig
from ugato_training.network import NetworkConfig
from ugato_training.run import Run, RunConfig
from ugato_training.search import SearchConfig
from ugato_training.selfplay import SelfPlayConfig
from ugato_training.evaluation import EvaluationConfig


def tiny_config(**overrides) -> RunConfig:
    settings = dict(
        network=NetworkConfig(blocks=1, channels=8, head_hidden=16),
        selfplay=SelfPlayConfig(search=SearchConfig(simulations=2, considered=2), opening_moves=2),
        train=TrainConfig(batch_size=16),
        games_per_iteration=2,
        train_steps_per_iteration=2,
        save_every=2,
        gate=GateConfig(games=2),
        curriculum=CurriculumConfig(max_sizes=(8,)),
        evaluation=EvaluationConfig(every=2, games=2, small=((8, 8),), medium=((8, 8),), large=((8, 8),)),
        seed=0,
    )
    settings.update(overrides)
    return RunConfig(**settings)


def same_state(a: Run, b: Run) -> None:
    assert a.iteration == b.iteration
    assert a.stage == b.stage
    for one, two in zip(a.network.state_dict().values(), b.network.state_dict().values()):
        assert torch.equal(one, two)
    for one, two in zip(a.best.state_dict().values(), b.best.state_dict().values()):
        assert torch.equal(one, two)
    assert torch.equal(a.generator.get_state(), b.generator.get_state())
    assert len(a.buffer) == len(b.buffer)
    for one, two in zip(a.buffer, b.buffer):
        assert torch.equal(one.cells, two.cells)
        assert torch.equal(one.constants, two.constants)
        assert torch.equal(one.policy, two.policy)
        assert torch.equal(one.value, two.value)


def test_a_resumed_run_matches_a_run_that_never_stopped(tmp_path: Path) -> None:
    straight = Run.start(tiny_config(), tmp_path / "straight")
    for _ in range(4):
        straight.iterate()

    first = Run.start(tiny_config(), tmp_path / "stopped")
    for _ in range(2):
        first.iterate()
    del first
    resumed = Run.resume(tmp_path / "stopped")
    assert resumed.iteration == 2
    for _ in range(2):
        resumed.iterate()

    same_state(straight, resumed)


def test_checkpoints_are_kept(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    for _ in range(4):
        run.iterate()

    names = sorted(path.name for path in (tmp_path / "checkpoints").iterdir())
    assert names == ["ckpt_00002.pt", "ckpt_00004.pt"]


def test_a_new_run_starts_from_random_weights_and_plays_its_own_games(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    assert run.iteration == 0 and not run.buffer
    other = Run.start(tiny_config(seed=1), tmp_path / "other")
    weights = next(iter(run.network.state_dict().values()))
    assert not torch.equal(weights, next(iter(other.network.state_dict().values())))

    run.iterate()

    assert run.buffer, "the first games are played by the first network"


def test_each_position_is_stored_once_and_compact(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    played = []
    real = run_module.play_games

    def recording(*args, **kwargs):
        games = real(*args, **kwargs)
        played.extend(example for game in games for example in game)
        return games

    run_module.play_games = recording
    try:
        run.iterate()
    finally:
        run_module.play_games = real

    assert isinstance(run.buffer, ReplayBuffer)
    assert len(run.buffer) == len(played)
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    assert all(isinstance(stored, StoredExample) for stored in state["buffer"])


def test_the_gate_decides_which_network_self_play_uses(tmp_path: Path) -> None:
    for win_rate, promoted in ((0.58, True), (0.52, False)):
        run = Run.start(tiny_config(), tmp_path / str(win_rate))
        run.gate = Gate(GateConfig(games=50), match=known_strength(win_rate))
        before = copy.deepcopy(run.best.state_dict())

        run.iterate()

        trained = run.network.state_dict()
        best = run.best.state_dict()
        assert all(torch.equal(best[k], trained[k]) for k in best) is promoted
        assert all(torch.equal(best[k], before[k]) for k in best) is not promoted
        assert run.best_iteration == (1 if promoted else 0)


def test_every_iteration_logs_its_progress(tmp_path: Path, capsys) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.run(3)

    lines = (tmp_path / "progress.jsonl").read_text().splitlines()
    entries = [json.loads(line) for line in lines]
    assert [e["iteration"] for e in entries] == [1, 2, 3]
    first = entries[0]
    assert set(first) == {
        "iteration", "stage", "max_size", "games", "positions", "buffer",
        "policy_loss", "value_loss", "margin_loss", "gate_score", "promoted",
        "best_iteration", "seconds", "time",
    }
    assert "evaluation" in entries[1], "the evaluation is due at iteration 2"
    assert first["games"] == run.config.games_per_iteration
    assert first["positions"] > 0 and first["buffer"] == first["positions"]
    assert 0 <= first["gate_score"] <= 1 and first["seconds"] > 0
    printed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("iteration")]
    assert len(printed) == 3 and printed[0].startswith("iteration 1 ")

    Run.resume(tmp_path).run(1)
    entries = [json.loads(line) for line in (tmp_path / "progress.jsonl").read_text().splitlines()]
    assert [e["iteration"] for e in entries] == [1, 2, 3, 4], "a resumed run appends"


def test_the_evaluation_is_logged_every_few_iterations(tmp_path: Path, capsys) -> None:
    Run.start(tiny_config(), tmp_path).run(4)

    entries = [json.loads(line) for line in (tmp_path / "progress.jsonl").read_text().splitlines()]
    assert ["evaluation" in entry for entry in entries] == [False, True, False, True]
    assert set(entries[1]["evaluation"]) == {"random"}
    assert set(entries[1]["evaluation"]["random"]) == {"small", "medium", "large"}
    printed = [line for line in capsys.readouterr().out.splitlines() if "vs random" in line]
    assert len(printed) == 2 and "of points" in printed[0]


def test_frozen_opponents_are_loaded_once_and_kept_on_resume(tmp_path: Path, monkeypatch) -> None:
    source = Run.start(tiny_config(), tmp_path / "source")
    source.save()
    checkpoint = str(tmp_path / "source" / "checkpoints" / "ckpt_00000.pt")
    config = tiny_config(
        evaluation=EvaluationConfig(
            every=1, games=2, small=((8, 8),), medium=((8, 8),), large=((8, 8),),
            checkpoints=(checkpoint,),
        )
    )
    loads = []
    real = run_module.load_opponents

    def counting(evaluation):
        loads.append(evaluation.checkpoints)
        return real(evaluation)

    monkeypatch.setattr(run_module, "load_opponents", counting)
    run = Run.start(config, tmp_path / "run")
    run.run(2)
    Run.resume(tmp_path / "run").run(1)

    assert loads == [(checkpoint,), (checkpoint,)], "once per start or resume"
    entries = [json.loads(line) for line in (tmp_path / "run" / "progress.jsonl").read_text().splitlines()]
    assert [set(entry["evaluation"]) for entry in entries] == [{"random", "ckpt_00000"}] * 3


def test_a_run_saved_with_tracking_settings_resumes_with_the_evaluation_default(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    config = state["config"].__dict__
    config["tracking"] = config.pop("evaluation")  # as pickled by an older version
    torch.save(state, tmp_path / "state.pt")

    resumed = Run.resume(tmp_path)

    assert resumed.config.evaluation == EvaluationConfig()
    assert resumed.config.games_per_iteration == 2


def test_a_run_saved_before_final_noise_existed_resumes_with_the_default(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    del state["config"].selfplay.search.__dict__["final_noise"]  # an older version
    torch.save(state, tmp_path / "state.pt")

    resumed = Run.resume(tmp_path)

    assert resumed.config.selfplay.search.final_noise == 0.0
    assert resumed.config.selfplay.search.simulations == 2
    resumed.iterate()


def test_the_gate_plays_the_networks_alone_with_its_sampling(tmp_path: Path, monkeypatch) -> None:
    run = Run.start(tiny_config(gate=GateConfig(games=4)), tmp_path)
    players: list[object] = []

    def no_search(*args, **kwargs):
        raise AssertionError("the gate must not search")

    def guarded(candidate, best, schedule):
        players.extend((candidate, best))
        with monkeypatch.context() as patch:
            patch.setattr(search_module, "gumbel_search", no_search)
            patch.setattr(selfplay_module, "gumbel_search", no_search)
            return play_match(candidate, best, schedule)

    run.gate = Gate(run.config.gate, match=guarded)

    run.iterate()

    assert [type(player) for player in players] == [ModelPlayer, ModelPlayer]
    for player in players:
        assert player.settings == dict.fromkeys(BUCKETS, run.config.gate.sampling)
    candidate, best = players
    assert candidate.evaluator.__self__ is run.network
    assert best.evaluator.__self__ is run.best


def test_self_play_passes_the_pool_games_to_play(tmp_path: Path, monkeypatch) -> None:
    run = Run.start(tiny_config(games_per_iteration=4), tmp_path)
    seen = []
    real = run_module.play_games

    def recording(evaluator, sizes, config, generator, opponents=None):
        seen.append(opponents)
        return real(evaluator, sizes, config, generator, opponents)

    monkeypatch.setattr(run_module, "play_games", recording)

    run.iterate()

    (opponents,) = seen
    assert len(opponents) == 4 and sum(game is not None for game in opponents) == 1


def test_pool_players_of_each_kind(tmp_path: Path, monkeypatch) -> None:
    run = Run.start(tiny_config(), tmp_path)

    assert isinstance(run._pool_player("random"), RandomPlayer)
    assert isinstance(run._pool_player("checkpoint"), RandomPlayer), "no checkpoint saved yet"

    run.iterate()
    run.save()
    checkpoint = run._pool_player("checkpoint")
    assert isinstance(checkpoint, ModelPlayer)
    assert checkpoint.settings == dict.fromkeys(BUCKETS, SamplingSettings(opening_moves=3, opening_temperature=1.0))
    assert run._pool_player("checkpoint").evaluator.__self__ is checkpoint.evaluator.__self__, "cached"

    noisy = run._pool_player("noisy")
    seen = []
    real = selfplay_module.gumbel_search

    def recording(games, evaluator, config, generator):
        seen.append((config.final_noise, evaluator.__self__))
        return real(games, evaluator, config, generator)

    monkeypatch.setattr(selfplay_module, "gumbel_search", recording)
    noisy(Games.new([(8, 8)], num_players=2))
    assert seen == [(1.0, run.network)]


def test_self_play_can_use_full_noise_for_the_first_iterations(tmp_path: Path, monkeypatch) -> None:
    assert (SelfPlayConfig().early_final_noise, SelfPlayConfig().early_iterations) == (1.0, 0)
    selfplay = dataclasses.replace(tiny_config().selfplay, early_iterations=2)
    run = Run.start(tiny_config(selfplay=selfplay), tmp_path)
    seen = []
    real = run_module.play_games

    def recording(evaluator, sizes, config, generator, opponents=None):
        seen.append(config.final_noise)
        return real(evaluator, sizes, config, generator, opponents)

    monkeypatch.setattr(run_module, "play_games", recording)

    for _ in range(3):
        run.iterate()

    assert seen == [1.0, 1.0, 0.0]


def test_a_run_saved_before_early_noise_existed_resumes_with_it(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    for name in ("early_final_noise", "early_iterations"):
        del state["config"].selfplay.__dict__[name]  # as pickled by an older version
    torch.save(state, tmp_path / "state.pt")

    selfplay = Run.resume(tmp_path).config.selfplay

    assert (selfplay.early_final_noise, selfplay.early_iterations) == (1.0, 0)


def test_a_run_saved_before_self_play_noise_existed_resumes_with_it(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    del state["config"].selfplay.__dict__["final_noise"]  # an older version
    torch.save(state, tmp_path / "state.pt")

    assert Run.resume(tmp_path).config.selfplay.final_noise == 0.0


def test_self_play_uses_the_latest_network_by_default(tmp_path: Path, monkeypatch) -> None:
    """Self-play follows the trained network, not the gate's best: in runs/v2
    the gate held self-play on iteration 23's network for 100 iterations."""
    assert SelfPlayConfig().player == "latest"
    real = run_module.play_games
    for player in ("latest", "best"):
        selfplay = dataclasses.replace(tiny_config().selfplay, player=player)
        run = Run.start(tiny_config(selfplay=selfplay), tmp_path / player)
        run.gate = Gate(GateConfig(games=50), match=known_strength(0.4))  # never promotes
        seen = []

        def recording(evaluator, sizes, config, generator, opponents=None):
            seen.append(evaluator.__self__)
            return real(evaluator, sizes, config, generator, opponents)

        monkeypatch.setattr(run_module, "play_games", recording)
        run.iterate()
        run.iterate()

        expected = run.network if player == "latest" else run.best
        assert seen == [expected, expected]
        assert run._pool_player("noisy").evaluator.__self__ is expected
        assert run.best_iteration == 0, "the gate still keeps its own best"


def test_a_run_saved_before_the_self_play_player_existed_resumes_with_latest(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()
    state = torch.load(tmp_path / "state.pt", weights_only=False)
    del state["config"].selfplay.__dict__["player"]  # an older version
    torch.save(state, tmp_path / "state.pt")

    assert Run.resume(tmp_path).config.selfplay.player == "latest"


def test_the_learning_rate_drops_at_the_given_iterations(tmp_path: Path) -> None:
    train = TrainConfig(batch_size=16, learning_rate=1e-3, learning_rate_drops=((3, 1e-4), (2, 3e-4)))
    assert [train.learning_rate_at(i) for i in (1, 2, 3, 9)] == [1e-3, 3e-4, 1e-4, 1e-4]
    run = Run.start(tiny_config(train=train), tmp_path)
    rates = []
    for _ in range(3):
        run.iterate()
        rates.append(run.optimizer.param_groups[0]["lr"])

    assert rates == [1e-3, 3e-4, 1e-4]


def test_without_gate_games_every_trained_network_becomes_the_best(tmp_path: Path) -> None:
    run = Run.start(tiny_config(gate=GateConfig(games=0)), tmp_path)
    run.iterate()

    entry = json.loads((tmp_path / "progress.jsonl").read_text().splitlines()[-1])
    assert (entry["gate_score"], entry["promoted"], run.best_iteration) == (None, True, 1)
    for one, two in zip(run.network.state_dict().values(), run.best.state_dict().values()):
        assert torch.equal(one, two)


def test_a_resumed_run_takes_changed_settings(tmp_path: Path) -> None:
    run = Run.start(tiny_config(), tmp_path)
    run.iterate()
    run.save()

    resumed = Run.resume(tmp_path, changes={"buffer_examples": 7, "train": {"learning_rate": 5e-4}})

    assert resumed.config.buffer_examples == 7 and resumed.buffer.stored.maxlen == 7
    assert resumed.config.train.learning_rate == 5e-4
    assert resumed.config.train.batch_size == 16


def test_the_defaults_are_the_settings_that_broke_the_plateau() -> None:
    """runs/v5 (design, decision 4, "Search that improves on its network")."""
    config = RunConfig()
    search = config.selfplay.search
    assert (search.c_scale, search.score_weight, search.rescale_q) == (1.0, 0.5, False)
    assert (config.selfplay.final_noise, config.selfplay.opening_moves) == (0.0, 8)
    assert (config.selfplay.policy_target, config.selfplay.player) == ("chosen", "latest")
    assert (config.buffer_examples, config.train_steps_per_iteration, config.gate.games) == (50_000, 60, 0)
