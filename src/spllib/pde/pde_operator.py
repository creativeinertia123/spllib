"""Spatial operator of the Black-Scholes PDE and its implicit time stepping.

The PDE, in calendar time and with ``L`` the spatial operator,

    dV/dt + L V = 0,    L = 0.5 vol^2 S^2 d2/dS2 + (r - q) S d/dS - r

is marched backward in time (``tau`` = time remaining) as
``(I - h L) V(tau + h) = V(tau)`` with central differences on a uniform grid.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from spllib.market import Market
else:
    from ..market import Market


def coefficients(spots: np.ndarray, dS: float, market: Market) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(lower, diag, upper)`` of ``L`` sampled at ``spots``."""
    gamma = market.vol**2 * spots**2 / dS**2
    delta = market.carry * spots / dS
    lower = 0.5 * (gamma - delta)
    diag = -gamma - market.rate
    upper = 0.5 * (gamma + delta)
    return lower, diag, upper


def implicit_matrix(
    spots: np.ndarray, dS: float, market: Market, step: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(lower, diag, upper)`` of ``I - step * L`` sampled at ``spots``."""
    lower, diag, upper = coefficients(spots, dS, market)
    return -step * lower, 1.0 - step * diag, -step * upper


def upwind_is_safe(lower: np.ndarray, diag: np.ndarray, upper: np.ndarray) -> bool:
    """True when the tridiagonal matrix is a diagonally dominant M-matrix."""
    row_sum = np.abs(lower) + np.abs(upper)
    return bool(np.all(diag > 0.0) and np.all(diag >= row_sum - 1e-14 * np.abs(diag)))


if __name__ == "__main__":
    market = Market(rate=0.05, div_yield=0.02, vol=0.3)
    spots = np.linspace(10.0, 20.0, 11)
    dS = float(spots[1] - spots[0])
    step = 0.01
    lower, diag, upper = implicit_matrix(spots, dS, market, step)
    print(f"spots={spots[0]:.1f}..{spots[-1]:.1f} ({len(spots)} nodes), dS={dS:.3f}, step={step}")
    print(f"lower={np.array2string(lower[1:4], precision=4)}")
    print(f"diag={np.array2string(diag[1:4], precision=4)}")
    print(f"upper={np.array2string(upper[:3], precision=4)}")
    print(f"upwind_is_safe={upwind_is_safe(lower, diag, upper)}")
