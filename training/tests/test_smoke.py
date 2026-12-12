"""End to end: a few iterations from random weights leave a usable checkpoint."""

import time
from pathlib import Path

import torch

from tests.test_run import tiny_config
from ugato_training.encoding import encode_games
from ugato_training.engine import Games
from ugato_training.network import Network
from ugato_training.run import Run


def test_a_short_run_leaves_a_valid_resumable_checkpoint(tmp_path: Path) -> None:
    started = time.monotonic()
    run = Run.start(tiny_config(save_every=10), tmp_path)

    run.run(iterations=3)

    # Saved at the end even though 3 is not a multiple of save_every.
    checkpoint = torch.load(tmp_path / "checkpoints" / "ckpt_00003.pt", weights_only=False)
    assert checkpoint["iteration"] == 3
    network = Network(checkpoint["network_config"])
    network.load_state_dict(checkpoint["network"])
    network.eval()
    out = network(encode_games(Games.new([(8, 8)], num_players=2)))
    assert out.policy_logits.shape == (1, 64)
    assert torch.isfinite(out.value).all()

    resumed = Run.resume(tmp_path)
    assert resumed.iteration == 3
    resumed.run(iterations=1)
    assert (tmp_path / "checkpoints" / "ckpt_00004.pt").exists()
    assert time.monotonic() - started < 120
