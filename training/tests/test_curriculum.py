"""The curriculum over board sizes."""

from pathlib import Path

import torch

from tests.test_run import tiny_config
from ugato_training.curriculum import CurriculumConfig, Curriculum
from ugato_training.run import Run


def sample(curriculum: Curriculum, stage: int, count: int = 400) -> list[tuple[int, int]]:
    return curriculum.sample_sizes(stage, count, torch.Generator().manual_seed(stage))


def test_default_stages_end_at_10_12_and_16() -> None:
    curriculum = Curriculum(CurriculumConfig())
    limits = [curriculum.max_size(stage) for stage in range(curriculum.stages)]

    assert limits == [10, 12, 16]
    final = sample(curriculum, curriculum.stages - 1, 4000)
    assert any(width == 16 and height == 16 for height, width in final)
    assert max(width for _, width in final) == 16, "larger boards are evaluated, not trained"


def test_sizes_stay_in_the_stage_range_with_width_at_least_height() -> None:
    curriculum = Curriculum(CurriculumConfig())
    for stage in range(curriculum.stages):
        for height, width in sample(curriculum, stage):
            assert 8 <= height <= width <= curriculum.max_size(stage)


def test_later_stages_still_mix_in_smaller_boards() -> None:
    curriculum = Curriculum(CurriculumConfig())
    for stage in range(1, curriculum.stages):
        previous = curriculum.max_size(stage - 1)
        widths = [width for _, width in sample(curriculum, stage)]
        new = sum(width > previous for width in widths)
        assert 0.3 < new / len(widths) < 0.7, stage
        assert min(widths) <= 10, "small boards are still played"


def test_evaluation_sizes_cover_the_stage() -> None:
    curriculum = Curriculum(CurriculumConfig())

    assert curriculum.evaluation_sizes(0) == [(8, 8), (8, 10), (10, 10)]
    assert curriculum.evaluation_sizes(curriculum.stages - 1) == [(8, 8), (8, 16), (16, 16)]
    assert Curriculum(CurriculumConfig(max_sizes=(8,))).evaluation_sizes(0) == [(8, 8)]


def test_only_the_final_stage_is_final() -> None:
    curriculum = Curriculum(CurriculumConfig(max_sizes=(10, 20, 30)))

    assert [curriculum.is_final(stage) for stage in range(3)] == [False, False, True]


def test_checkpoints_are_tagged_with_the_stage_they_were_trained_in(tmp_path: Path) -> None:
    curriculum = CurriculumConfig(max_sizes=(8, 9), stage_iterations=(2,))
    run = Run.start(tiny_config(curriculum=curriculum, save_every=1), tmp_path)

    for _ in range(3):
        run.iterate()

    stages = [
        torch.load(tmp_path / "checkpoints" / f"ckpt_{i:05d}.pt", weights_only=False)["stage"]
        for i in (1, 2, 3)
    ]
    assert stages == [0, 0, 1]
    assert run.stage == 1


def test_only_checkpoints_of_the_default_final_stage_are_marked_final(tmp_path: Path) -> None:
    run = Run.start(tiny_config(curriculum=CurriculumConfig(), save_every=1), tmp_path)
    finals = []
    for _ in range(3):
        run.iterate()
        finals.append(
            torch.load(tmp_path / "checkpoints" / f"ckpt_{run.iteration:05d}.pt", weights_only=False)[
                "final_stage"
            ]
        )
        run.advance_stage()

    assert finals == [False, False, True]


def test_a_stage_can_be_ended_by_hand(tmp_path: Path) -> None:
    curriculum = CurriculumConfig(max_sizes=(8, 9))
    run = Run.start(tiny_config(curriculum=curriculum), tmp_path)

    run.advance_stage()
    run.advance_stage()  # already in the final stage: no change

    assert run.stage == 1
