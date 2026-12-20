import numpy as np
import pytest

from spllib import Market
from spllib.pde import boundary, grid, pde_operator


def test_uniform_grid_validation():
    with pytest.raises(ValueError):
        grid.uniform_grid(0.0, 1.0, 0)
    with pytest.raises(ValueError):
        grid.uniform_grid(1.0, 1.0, 10)
    g = grid.uniform_grid(0.0, 1.0, 10)
    assert len(g.nodes) == 11
    assert g.step == pytest.approx(0.1)


def test_spot_aligned_grid_places_spot_on_a_node():
    g = grid.spot_aligned_grid(80.0, 300.0, 100.0, 400)
    assert np.min(np.abs(g.nodes - 100.0)) == 0.0
    assert g.lower == pytest.approx(80.0)
    assert g.n_intervals == 400
    dS = g.step
    assert (300.0 - 80.0) / 400 / 1.25 <= dS <= (300.0 - 80.0) / 400 * 1.25


def test_spot_aligned_grid_falls_back_when_step_would_change_too_much():
    # spot less than one interval above the barrier: aligning would multiply the step
    g = grid.spot_aligned_grid(99.2, 300.0, 100.0, 400)
    assert g.lower == pytest.approx(99.2)
    assert g.upper == pytest.approx(300.0)


def test_barrier_lands_on_a_boundary_node():
    market = Market(rate=0.03, div_yield=0.01, vol=0.3)
    for kind, barrier in (("down-and-out", 80.0), ("up-and-out", 120.0)):
        problem = boundary.barrier_problem(
            spot=100.0, strike=100.0, barrier=barrier, expiry=1.0, kind=kind,
            option_type="call", rebate=0.0, rebate_at="hit", market=market,
        )
        if kind.startswith("down"):
            assert problem.lower == barrier
        else:
            assert problem.upper == barrier


def test_upwind_flag_reports_diagonal_dominance():
    market = Market(rate=0.05, div_yield=0.02, vol=0.3)
    spots = np.linspace(10.0, 20.0, 11)
    dS = spots[1] - spots[0]
    lower, diag, upper = pde_operator.implicit_matrix(spots, dS, market, 0.01)
    assert pde_operator.upwind_is_safe(lower, diag, upper)
    # huge carry breaks diagonal dominance
    lower, diag, upper = pde_operator.implicit_matrix(spots, dS, Market(rate=50.0, vol=0.01), 0.01)
    assert not pde_operator.upwind_is_safe(lower, diag, upper)


def test_operator_implicit_matrix_is_solved_by_banded_solver():
    from spllib.pde import thomas

    market = Market(rate=0.05, div_yield=0.02, vol=0.3)
    spots = np.linspace(10.0, 20.0, 11)
    dS = spots[1] - spots[0]
    lower, diag, upper = pde_operator.implicit_matrix(spots, dS, market, 0.01)
    rhs = np.linspace(1.0, 2.0, len(spots))
    x = thomas.solve(lower, diag, upper, rhs)
    # verify by dense assembly
    dense = np.diag(diag)
    dense += np.diag(upper[:-1], 1)
    dense += np.diag(lower[1:], -1)
    np.testing.assert_allclose(dense @ x, rhs, atol=1e-10)
