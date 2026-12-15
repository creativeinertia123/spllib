"""Spot grids.

Grids are uniform. Two rules matter for accuracy:

- a barrier always sits exactly on a boundary node, because it is imposed as a
  Dirichlet condition;
- the spot is placed exactly on a node whenever the far end of the domain is
  artificial and free to move, which removes the interpolation error at the one
  point anybody cares about. When both ends are pinned (up barriers, where zero
  and the barrier are both exact), the spot read-off falls back to a cubic
  spline instead.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Grid:
    nodes: np.ndarray

    def __post_init__(self) -> None:
        if self.nodes.ndim != 1 or len(self.nodes) < 2:
            raise ValueError("a grid needs at least two nodes")
        if np.any(np.diff(self.nodes) <= 0.0):
            raise ValueError("grid nodes must be strictly increasing")

    @property
    def n_intervals(self) -> int:
        return len(self.nodes) - 1

    @property
    def step(self) -> float:
        return float(self.nodes[1] - self.nodes[0])

    @property
    def lower(self) -> float:
        return float(self.nodes[0])

    @property
    def upper(self) -> float:
        return float(self.nodes[-1])


def uniform_grid(lower: float, upper: float, n_intervals: int) -> Grid:
    if n_intervals < 1:
        raise ValueError("n_intervals must be positive")
    if not upper > lower:
        raise ValueError(f"upper ({upper}) must exceed lower ({lower})")
    return Grid(np.linspace(lower, upper, n_intervals + 1))


def spot_aligned_grid(
    lower: float,
    upper: float,
    spot: float,
    n_intervals: int,
    max_step_ratio: float = 1.25,
) -> Grid:
    """Uniform grid on ``[lower, upper]`` that puts ``spot`` on a node.

    The far end is allowed to move so that the spot lands on a node. If that
    would change the spacing by more than ``max_step_ratio`` (the spot is only
    a few intervals above ``lower``), the domain is kept unchanged and the
    caller falls back to interpolation.
    """
    if not upper > lower:
        raise ValueError(f"upper ({upper}) must exceed lower ({lower})")
    if not lower < spot < upper:
        raise ValueError(f"spot ({spot}) must lie inside ({lower}, {upper})")
    n = n_intervals
    step = (upper - lower) / n
    m = int(round((spot - lower) / step))
    if m < 1 or m >= n:
        return uniform_grid(lower, upper, n)
    aligned = (spot - lower) / m
    if aligned > max_step_ratio * step or aligned < step / max_step_ratio:
        return uniform_grid(lower, upper, n)
    return uniform_grid(lower, lower + n * aligned, n)
