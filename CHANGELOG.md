# Changelog

All notable changes to `spllib` are recorded here. Versions follow
[PEP 440](https://peps.python.org/pep-0440/).

## 0.0.1 — 2026-12-19

First public release: single-barrier options (M1).

- `Market`, `BarrierOption` (down/up × out/in × call/put), continuous
  monitoring, European exercise, cash rebates at hit or expiry.
- θ-scheme finite-difference engine with Crank–Nicolson and Rannacher
  start-up, node-aligned barrier, `scipy.linalg.solve_banded` linear solves.
- Analytic Black–Scholes and barrier reference formulas in
  `spllib.analytics`.
- Greeks: delta, gamma, theta, vega, rho.
- Example: `examples/barrier_single.py`; standalone prototype demo
  `down_and_out_call.py`.
- Test suite: 148 tests including analytic cross-checks, parity, bounds,
  monotonicity and convergence.
