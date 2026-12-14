"""Long runs ask Windows to stay awake while the screen is off."""

import json
from pathlib import Path

import pytest
import torch

from ugato_training import keep_awake as keep_awake_module
from ugato_training.keep_awake import ES_CONTINUOUS, ES_SYSTEM_REQUIRED, keep_awake
from ugato_training.ladder_cli import main as ladder_main
from ugato_training.network import Network, NetworkConfig
from ugato_training.train import main as train_main


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The execution states asked of Windows, in order."""
    asked: list[int] = []
    monkeypatch.setattr(keep_awake_module, "_set_execution_state", asked.append)
    return asked


def test_the_system_is_kept_awake_inside_the_block_and_released_after(requests: list[int]) -> None:
    with keep_awake():
        assert requests == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED]

    assert requests == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS]


def test_it_is_released_when_the_block_fails(requests: list[int]) -> None:
    with pytest.raises(RuntimeError):
        with keep_awake():
            raise RuntimeError("the run failed")

    assert requests[-1] == ES_CONTINUOUS


def test_the_screen_is_not_kept_on(requests: list[int]) -> None:
    with keep_awake():
        pass

    assert not any(state & 0x00000002 for state in requests)  # ES_DISPLAY_REQUIRED


def test_the_training_entry_point_keeps_the_system_awake(tmp_path: Path, requests: list[int]) -> None:
    tiny = {
        "network": {"blocks": 1, "channels": 8, "head_hidden": 16},
        "selfplay": {"search": {"simulations": 2, "considered": 2}, "opening_moves": 2},
        "train": {"batch_size": 16},
        "games_per_iteration": 2,
        "train_steps_per_iteration": 2,
        "save_every": 10,
        "gate": {"games": 2},
        "curriculum": {"max_sizes": [8]},
    }
    config = tmp_path / "tiny.json"
    config.write_text(json.dumps(tiny))

    train_main(["--output", str(tmp_path / "run"), "--config", str(config), "--iterations", "1"])

    assert requests == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS]


def test_the_ladder_entry_point_keeps_the_system_awake(tmp_path: Path, requests: list[int]) -> None:
    net = Network(NetworkConfig(blocks=1, channels=8, head_hidden=8))
    checkpoint = tmp_path / "ckpt_00001.pt"
    torch.save(
        {
            "iteration": 1,
            "stage": 0,
            "final_stage": False,
            "network_config": net.config,
            "network": net.state_dict(),
        },
        checkpoint,
    )
    config = tmp_path / "ladder.json"
    config.write_text(
        json.dumps(
            {
                "games_per_pair": 2,
                "bucket_sizes": {"small": [[8, 8]], "medium": [[13, 13]], "large": [[21, 21]]},
                "grid": [{"band": 0.95}],
            }
        )
    )

    ladder_main(["--checkpoints", str(checkpoint), "--output", str(tmp_path / "out"), "--config", str(config)])

    assert requests == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS]
