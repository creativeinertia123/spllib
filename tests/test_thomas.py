import numpy as np
import pytest

from spllib.pde import thomas


def _random_system(n: int, rng: np.random.Generator):
    lower = rng.uniform(-2.0, 2.0, n)
    upper = rng.uniform(-2.0, 2.0, n)
    lower[0] = 0.0
    upper[-1] = 0.0
    diag = np.abs(lower) + np.abs(upper) + rng.uniform(1.0, 3.0, n)
    rhs = rng.uniform(-5.0, 5.0, n)
    return lower, diag, upper, rhs


@pytest.mark.parametrize("n", [1, 2, 3, 5, 10, 50])
def test_thomas_matches_banded_solver(n):
    rng = np.random.default_rng(1234 + n)
    lower, diag, upper, rhs = _random_system(n, rng)
    x = thomas.thomas(lower, diag, upper, rhs)
    ref = thomas.solve(lower, diag, upper, rhs)
    np.testing.assert_allclose(x, ref, rtol=1e-11, atol=1e-11)


@pytest.mark.parametrize("n", [1, 2, 5, 20])
def test_thomas_residual_is_small(n):
    rng = np.random.default_rng(99 + n)
    lower, diag, upper, rhs = _random_system(n, rng)
    x = thomas.thomas(lower, diag, upper, rhs)
    residual = diag * x
    residual[:-1] += upper[:-1] * x[1:]
    residual[1:] += lower[1:] * x[:-1]
    assert np.max(np.abs(residual - rhs)) < 1e-10


def test_empty_system():
    empty = np.empty(0)
    assert thomas.thomas(empty, empty, empty, empty).shape == (0,)
    assert thomas.solve(empty, empty, empty, empty).shape == (0,)


def test_mismatched_lengths_raise():
    with pytest.raises(ValueError):
        thomas.thomas(np.zeros(3), np.ones(3), np.zeros(3), np.ones(2))
    with pytest.raises(ValueError):
        thomas.thomas(np.zeros(3), np.ones(2), np.zeros(3), np.ones(3))


def test_zero_pivot_raises():
    with pytest.raises(np.linalg.LinAlgError):
        thomas.thomas(np.zeros(2), np.zeros(2), np.zeros(2), np.ones(2))
