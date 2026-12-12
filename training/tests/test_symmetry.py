"""Policy indexes and board symmetries (`ai-model-format`)."""

import pytest
import torch

from ugato_training.symmetry import (
    cell_index,
    index_cell,
    policy_back,
    symmetries,
    transform_planes,
    transform_policy,
)

SIZES = [(8, 8), (8, 10), (5, 5), (3, 4)]  # (height, width)


def test_cell_2_3_of_a_10x8_board_is_index_23() -> None:
    assert cell_index(2, 3, width=10) == 23
    assert index_cell(23, width=10) == (2, 3)


@pytest.mark.parametrize(("height", "width"), SIZES)
def test_index_and_cell_are_inverse(height: int, width: int) -> None:
    for row in range(height):
        for col in range(width):
            index = cell_index(row, col, width)
            assert index == row * width + col
            assert index_cell(index, width) == (row, col)


def test_square_boards_have_8_symmetries_and_others_4() -> None:
    assert len(symmetries(8, 8)) == 8
    assert len(symmetries(8, 10)) == 4


@pytest.mark.parametrize(("height", "width"), SIZES)
def test_every_symmetry_is_distinct_and_keeps_the_shape(height: int, width: int) -> None:
    board = torch.arange(height * width, dtype=torch.float32).view(1, 1, height, width)

    seen = set()
    for symmetry in symmetries(height, width):
        moved = transform_planes(board, symmetry)
        assert moved.shape == board.shape
        seen.add(tuple(moved.flatten().tolist()))

    assert len(seen) == len(symmetries(height, width))


@pytest.mark.parametrize(("height", "width"), SIZES)
def test_a_policy_moves_with_its_position(height: int, width: int) -> None:
    """A cell's score follows the cell when the board is transformed."""
    for symmetry in symmetries(height, width):
        for index in range(height * width):
            plane = torch.zeros(1, 1, height, width)
            plane[0, 0, index // width, index % width] = 1
            policy = torch.zeros(1, height * width)
            policy[0, index] = 1

            moved_plane = transform_planes(plane, symmetry).flatten(1)
            assert torch.equal(transform_policy(policy, symmetry, height, width), moved_plane)


@pytest.mark.parametrize(("height", "width"), SIZES)
def test_policies_and_positions_map_back_exactly(height: int, width: int) -> None:
    generator = torch.Generator().manual_seed(0)
    planes = torch.rand(2, 24, height, width, generator=generator)
    policy = torch.rand(2, height * width, generator=generator)

    for symmetry in symmetries(height, width):
        moved = transform_policy(policy, symmetry, height, width)
        assert torch.equal(policy_back(moved, symmetry, height, width), policy)
        back = transform_planes(transform_planes(planes, symmetry), symmetry, inverse=True)
        assert torch.equal(back, planes)


def test_a_network_evaluated_on_a_transformed_board_maps_back() -> None:
    """With a network that scores each cell by its own content, evaluating a
    transformed board and mapping the policy back gives the original."""
    height, width = 8, 10
    planes = torch.rand(1, 24, height, width, generator=torch.Generator().manual_seed(1))

    def network(x: torch.Tensor) -> torch.Tensor:
        return x[:, 0].flatten(1)

    direct = network(planes)
    for symmetry in symmetries(height, width):
        logits = network(transform_planes(planes, symmetry))
        assert torch.equal(policy_back(logits, symmetry, height, width), direct)
