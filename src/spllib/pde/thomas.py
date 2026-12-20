"""Tridiagonal solvers.

Conventions for the three diagonals, used consistently everywhere in the
package: ``lower[i]`` is the sub-diagonal entry of row ``i + 1``, ``upper[i]``
the super-diagonal entry of row ``i``, so the matrix is

    [ diag[0]  upper[0]                       ]
    [ lower[1] diag[1]  upper[1]              ]
    [          lower[2] diag[2]  ...          ]

``thomas`` is the reference implementation used by the tests; ``solve`` wraps
the compiled banded solver that pricing uses.
"""

from __future__ import annotations

import numpy as np
from scipy.linalg import solve_banded as _solve_banded


def _check_shapes(lower: np.ndarray, diag: np.ndarray, upper: np.ndarray) -> None:
    n = len(diag)
    if len(lower) != n or len(upper) != n:
        raise ValueError("lower, diag and upper must have the same length")


def thomas(lower: np.ndarray, diag: np.ndarray, upper: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """Solve a tridiagonal system with the Thomas algorithm."""
    lower = np.asarray(lower, dtype=float)
    diag = np.asarray(diag, dtype=float)
    upper = np.asarray(upper, dtype=float)
    rhs = np.asarray(rhs, dtype=float)
    _check_shapes(lower, diag, upper)
    n = len(diag)
    if len(rhs) != n:
        raise ValueError("rhs must have the same length as diag")
    if n == 0:
        return np.empty(0)

    sec_diag = np.zeros(n)
    third_diag = np.zeros(n)
    beta = diag[0]
    if beta == 0.0:
        raise np.linalg.LinAlgError("zero pivot in thomas")
    sec_diag[0] = upper[0] / beta
    third_diag[0] = rhs[0] / beta
    for i in range(1, n):
        beta = diag[i] - lower[i] * sec_diag[i - 1]
        if beta == 0.0:
            raise np.linalg.LinAlgError("zero pivot in thomas")
        if i < n - 1:
            sec_diag[i] = upper[i] / beta
        third_diag[i] = (rhs[i] - lower[i] * third_diag[i - 1]) / beta

    x = np.empty(n)
    x[-1] = third_diag[-1]
    for i in range(n - 2, -1, -1):
        x[i] = third_diag[i] - sec_diag[i] * x[i + 1]
    return x


def solve(lower: np.ndarray, diag: np.ndarray, upper: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """Solve the same system with ``scipy.linalg.solve_banded``."""
    lower = np.asarray(lower, dtype=float)
    diag = np.asarray(diag, dtype=float)
    upper = np.asarray(upper, dtype=float)
    rhs = np.asarray(rhs, dtype=float)
    _check_shapes(lower, diag, upper)
    n = len(diag)
    if n == 0:
        return np.empty(0)
    banded = np.zeros((3, n))
    banded[0, 1:] = upper[:-1]
    banded[1, :] = diag
    banded[2, :-1] = lower[1:]
    # converts the package's three-diagonal convention into the storage layout scipy.linalg.solve_banded expects
    return _solve_banded((1, 1), banded, rhs)
