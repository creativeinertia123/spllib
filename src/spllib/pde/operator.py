"""Spatial operator of the Black-Scholes PDE and its implicit time stepping.

The PDE, in calendar time and with ``L`` the spatial operator,

    dV/dt + L V = 0,    L = 0.5 vol^2 S^2 d2/dS2 + (r - q) S d/dS - r

is marched backward in time (``tau`` = time remaining) as
``(I - h L) V(tau + h) = V(tau)`` with central differences on a uniform grid.
"""

from __future__ import annotations

import numpy as np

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
    n = len(diag)
    row_sum = np.abs(lower) + np.abs(upper)
    return bool(np.all(diag > 0.0) and np.all(diag >= row_sum - 1e-14 * np.abs(diag)))
