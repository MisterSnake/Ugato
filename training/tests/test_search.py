"""Gumbel search over the tensor engine, with a fake network."""

import torch

from tests.support import parse_grid
from ugato_training.engine import Games
from ugato_training.search import SearchConfig, gumbel_search

SCORE_0 = 18  # plane of the mover's score
SCORE_1 = 19  # plane of the next seat's score


class ScoreReader:
    """A fake network: uniform policy, and a value that favors whoever leads
    on score. It counts the positions it evaluates."""

    def __init__(self, steepness: float = 3.0) -> None:
        self.positions = 0
        self.steepness = steepness

    def __call__(self, planes: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        self.positions += planes.shape[0]
        batch, _, height, width = planes.shape
        lead = (planes[:, SCORE_0] - planes[:, SCORE_1]).amax(dim=(1, 2))
        lead = lead * height * width / 5  # back to points
        mover_wins = torch.sigmoid(self.steepness * lead)
        value = torch.zeros(batch, 6)
        value[:, 0] = mover_wins
        value[:, 1] = 1 - mover_wins
        return torch.zeros(batch, height * width), value


def u_position() -> Games:
    """R to move; marking (1, 2) completes a U, no other cell scores."""
    owner, disabled = parse_grid(["R.R.", "RR..", "BB.."], ["R", "B"])
    return Games.from_position(owner, disabled, torch.tensor([0, 0]), current=0)


def test_improved_policy_favors_the_move_that_completes_a_u() -> None:
    games = u_position()
    config = SearchConfig(simulations=16, considered=8)

    result = gumbel_search(games, ScoreReader(), config, torch.Generator().manual_seed(0))

    u_cell = games.cell_index(1, 2)
    policy = result.policy[0]
    assert policy.argmax() == u_cell
    assert policy[u_cell] > 0.5
    assert torch.isclose(policy.sum(), torch.tensor(1.0))
    assert (policy[~games.legal_marks()[0]] == 0).all()


def test_rescaled_q_sharpens_the_policy_when_values_barely_differ() -> None:
    """A unsure network: the U moves the value by about 0.02. Rescaled by the
    node's own range of Q, that is still the largest gap, so the improved
    policy picks the U clearly; on the fixed [-1, 1] range it stays flat."""
    games = u_position()
    u_cell = games.cell_index(1, 2)

    def policy(rescale_q: bool) -> torch.Tensor:
        config = SearchConfig(simulations=16, considered=8, rescale_q=rescale_q)
        generator = torch.Generator().manual_seed(0)
        return gumbel_search(games, ScoreReader(steepness=0.02), config, generator).policy[0]

    assert policy(True)[u_cell] > 0.5
    assert policy(False)[u_cell] < 0.25


def test_with_full_final_noise_the_chosen_move_is_mostly_the_one_that_completes_a_u() -> None:
    """With the published method's noise the chosen action is a sample, so it
    is the best move for most seeds, not all."""
    games = u_position()
    u_cell = games.cell_index(1, 2)
    config = SearchConfig(simulations=16, considered=8, final_noise=1.0)

    chosen = [
        int(gumbel_search(games, ScoreReader(), config, torch.Generator().manual_seed(s)).action[0])
        for s in range(20)
    ]

    assert all(games.legal_marks()[0, cell] for cell in chosen)
    assert chosen.count(u_cell) >= 14


def test_runs_the_configured_number_of_simulations() -> None:
    # Empty 8x8 boards: no simulation can reach the end of a game.
    for simulations in (4, 16, 32):
        games = Games.new([(8, 8), (8, 8)], num_players=2)
        network = ScoreReader()
        config = SearchConfig(simulations=simulations, considered=8)

        result = gumbel_search(games, network, config, torch.Generator().manual_seed(1))

        assert result.root_visits.tolist() == [simulations, simulations]
        # The two roots, then one new position per simulation of each game.
        assert network.positions == 2 + 2 * simulations


def test_same_seed_same_result() -> None:
    config = SearchConfig(simulations=16, considered=4)

    first = gumbel_search(u_position(), ScoreReader(), config, torch.Generator().manual_seed(3))
    second = gumbel_search(u_position(), ScoreReader(), config, torch.Generator().manual_seed(3))

    assert torch.equal(first.policy, second.policy)
    assert torch.equal(first.action, second.action)


def test_a_pending_choice_is_searched_over_its_candidates() -> None:
    owner, disabled = parse_grid(["R.R.R", "RR.RR", "....."], ["R", "B"])
    games = Games.from_position(owner, disabled, torch.tensor([0, 0]), current=0)
    games.mark(games.cell_index(1, 2))
    assert games.choosing[0]

    result = gumbel_search(
        games, ScoreReader(), SearchConfig(simulations=8), torch.Generator().manual_seed(0)
    )

    assert torch.isclose(result.choice_policy[0, :2].sum(), torch.tensor(1.0))
    assert (result.choice_policy[0, 2:] == 0).all()
    assert (result.policy[0] == 0).all()
    assert int(result.action[0]) in (0, 1)
    assert result.root_visits.tolist() == [8]


def test_without_final_noise_the_best_considered_move_is_always_chosen() -> None:
    games = u_position()  # 6 empty cells: every one is considered
    u_cell = games.cell_index(1, 2)
    config = SearchConfig(simulations=16, considered=8, final_noise=0.0)

    chosen = {
        int(gumbel_search(games, ScoreReader(), config, torch.Generator().manual_seed(s)).action[0])
        for s in range(20)
    }

    assert chosen == {u_cell}



def test_the_default_plays_the_best_considered_move() -> None:
    assert SearchConfig().final_noise == 0.0




def test_the_point_margin_separates_moves_that_all_draw() -> None:
    """With win/draw/loss alone, every move of a sure draw has value 0; with
    the score utility, the predicted margin ranks them."""
    from ugato_training.encoding import EMPTY_PLANE

    games = Games.new([(8, 8)], num_players=2)

    def evaluator(planes):
        batch = planes.shape[0]
        value = torch.zeros(batch, 6)
        value[:, 5] = 1.0  # a sure draw
        corner_marked = planes[:, EMPTY_PLANE, 0, 0] == 0
        # After the corner is marked, the player to move is 3 points behind.
        margin = torch.zeros(batch, 5)
        margin[:, 0] = torch.where(corner_marked, -3.0, 0.0)
        margin[:, 1] = -margin[:, 0]
        return torch.zeros(batch, planes.shape[2] * planes.shape[3]), value, margin

    def policy(config: SearchConfig) -> torch.Tensor:
        result = gumbel_search(games, evaluator, config, torch.Generator().manual_seed(0))
        return result.policy[0, : 8 * 8]

    plain = policy(SearchConfig(simulations=64, considered=64, score_weight=0.0))
    scored = policy(SearchConfig(simulations=64, considered=64, score_weight=1.0))

    assert torch.allclose(plain, torch.full_like(plain, 1 / 64)), "draws alone: no preference"
    assert scored[0] > scored[1:].max(), "marking the corner puts the opponent 3 points behind"


def test_terminal_values_mix_in_the_real_margin() -> None:
    from ugato_training.search import terminal_values

    games = Games.new([(8, 8)], num_players=2)
    games.scores[0] = torch.tensor([4, 4])
    assert terminal_values(games, SearchConfig(score_weight=1.0)).tolist() == [0.0, 0.0]
    games.scores[0] = torch.tensor([4, 1])
    values = terminal_values(games, SearchConfig(score_weight=1.0))
    assert values[0] > 0.9 and values[1] < -0.9
    assert abs(values[0]) <= 1 and abs(values[1]) <= 1
