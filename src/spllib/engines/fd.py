"""One-dimensional backward finite-difference engine.

General theta scheme, theta = 1 being implicit Euler and theta = 1/2
Crank-Nicolson::

    (I - theta h L) V(tau + h) = (I + (1 - theta) h L) V(tau)

The payoff kink at the strike limits a pure theta scheme to first order in the
time step and makes Crank-Nicolson ring. Both are cured by the Rannacher
start-up: the first few steps are taken at half size and fully implicitly,
which damps the kink before the second-order march begins.

Boundary conditions enter through ``L V`` evaluated on the previous slice, so
the boundary nodes never appear in the unknown vector; that keeps the assembly
of the right-hand side to one matrix-vector product.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from ..market import Market
from ..pde import boundary, grid, pde_operator, thomas


@dataclass(frozen=True)
class FDSettings:
    """Grid and time-step controls.

    ``n_spots`` is the number of spot intervals at the nominal domain width
    (so ``n_spots + 1`` nodes); the engine scales it up proportionally when
    the diffusion-scaled domain is wider than the nominal one, keeping the spot
    step roughly constant. ``n_times`` is the number of time steps of the
    backward march. ``domain_multiple`` sets the floor of the far end at
    ``multiple * max(spot, strike)`` for down barriers, and ``domain_std`` the
    diffusion factor: the far end is never closer than
    ``exp(domain_std * vol * sqrt(expiry)) * max(spot, strike)`` (0 disables the
    factor). ``rannacher_steps`` is the number of half-sized fully implicit
    steps taken at expiry (even; 0 disables the start-up), and ``theta`` the
    scheme weight: 1.0 is implicit Euler, 0.5 Crank-Nicolson.
    """

    n_spots: int = 800
    n_times: int = 1000
    domain_multiple: float = 2.0
    domain_std: float = 3.0
    rannacher_steps: int = 4
    theta: float = 0.5

    def __post_init__(self) -> None:
        if self.n_spots < 2:
            raise ValueError(f"n_spots must be at least 2, got {self.n_spots!r}")
        if self.n_times < 1:
            raise ValueError(f"n_times must be at least 1, got {self.n_times!r}")
        if self.domain_multiple <= 1.0:
            raise ValueError(f"domain_multiple must exceed 1, got {self.domain_multiple!r}")
        if self.domain_std < 0.0:
            raise ValueError(f"domain_std must be non-negative, got {self.domain_std!r}")
        if self.rannacher_steps < 0 or self.rannacher_steps % 2 != 0:
            raise ValueError(f"rannacher_steps must be a non-negative even integer, got {self.rannacher_steps!r}")
        if not 0.5 <= self.theta <= 1.0:
            raise ValueError(f"theta must lie in [0.5, 1], got {self.theta!r}")


@dataclass(frozen=True)
class LocalSolution:
    """Option value on the spot grid, with local derivatives at the spot."""

    grid: grid.Grid
    values: np.ndarray
    spot: float
    market: Market

    def _spline(self) -> CubicSpline:
        return CubicSpline(self.grid.nodes, self.values)

    def value(self) -> float:
        return float(self._spline()(self.spot))

    def delta(self) -> float:
        return float(self._spline()(self.spot, 1))

    def gamma(self) -> float:
        return float(self._spline()(self.spot, 2))

    def local_derivatives(self) -> tuple[float, float, float]:
        """``(value, delta, gamma)`` at the spot from one spline build."""
        spline = self._spline()
        return (
            float(spline(self.spot)),
            float(spline(self.spot, 1)),
            float(spline(self.spot, 2)),
        )


def time_steps(expiry: float, n_times: int, rannacher_steps: int) -> list[tuple[float, float, bool]]:
    """Return ``(step, tau_after_step, is_startup)`` triples covering ``expiry``."""
    dt = expiry / n_times
    n_half = min(rannacher_steps, 2 * n_times)
    steps: list[tuple[float, float, bool]] = []
    tau = 0.0
    for _ in range(n_half):
        tau += 0.5 * dt
        steps.append((0.5 * dt, tau, True))
    for _ in range(n_times - n_half // 2):
        tau += dt
        steps.append((dt, tau, False))
    return steps


def solve(problem: boundary.Problem, market: Market, settings: FDSettings) -> LocalSolution:
    """March the scheme backward from expiry to today."""
    if problem.expiry <= 0.0:
        raise ValueError("expiry must be positive")
    n_intervals = settings.n_spots
    width = problem.upper - problem.lower
    if problem.nominal_width > 0.0 and width > problem.nominal_width:
        n_intervals = int(math.ceil(n_intervals * width / problem.nominal_width))
    if problem.align_spot:
        nodes = grid.spot_aligned_grid(problem.lower, problem.upper, problem.spot, n_intervals).nodes
    else:
        nodes = grid.uniform_grid(problem.lower, problem.upper, n_intervals).nodes
    dS = float(nodes[1] - nodes[0])

    values = np.asarray(problem.terminal(nodes), dtype=float).copy()
    if values.shape != nodes.shape:
        raise ValueError("terminal condition must return one value per grid node")

    interior = nodes[1:-1]
    c_lower, c_diag, c_upper = pde_operator.coefficients(interior, dS, market)
    systems: dict[tuple[float, float], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    for step, tau, startup in time_steps(problem.expiry, settings.n_times, settings.rannacher_steps):
        theta = 1.0 if startup else settings.theta
        key = (step, theta)
        system = systems.get(key)
        if system is None:
            system = (1.0 - theta * step * c_diag, -theta * step * c_lower, -theta * step * c_upper)
            systems[key] = system
        diag, lower, upper = system

        lo_value = problem.lower_value(tau, float(nodes[0]))
        hi_value = problem.upper_value(tau, float(nodes[-1]))

        if theta < 1.0:
            lhs_old = c_lower * values[:-2] + c_diag * values[1:-1] + c_upper * values[2:]
            rhs = values[1:-1] + (1.0 - theta) * step * lhs_old
        else:
            rhs = values[1:-1].copy()
        rhs[0] += theta * step * c_lower[0] * lo_value
        rhs[-1] += theta * step * c_upper[-1] * hi_value

        values[1:-1] = thomas.solve(lower, diag, upper, rhs)
        values[0] = lo_value
        values[-1] = hi_value

    return LocalSolution(grid=grid.Grid(nodes), values=values, spot=problem.spot, market=market)


def price(problem: boundary.Problem, market: Market, settings: FDSettings) -> float:
    return solve(problem, market, settings).value()
