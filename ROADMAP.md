# spllib → PyPI Roadmap

**Final goal:** a Python package named `spllib` covering **binary, barrier and Asian options**, published on PyPI.

**Status (2026-12-19):** M1 published to PyPI as `spllib 0.0.1`
(https://pypi.org/project/spllib/0.0.1/) — the package skeleton and the
single-barrier finite-difference product exist under `src/spllib`, with a
pytest suite, CI and docs. `pip install spllib` verified in a clean venv.
Double barriers (0.0.2), digital (M2, 0.0.3) and Asian (M3, 0.0.4) products
remain for later releases. Repo: https://github.com/creativeinertia123/spllib (main, tag `v0.0.1`).

This roadmap starts from `down_and_out_call.py` and turns it into a tested, installable package. It is ordered so each milestone leaves the repo in a working state.

---

## 1. Baseline: what exists today

| Item | State |
|---|---|
| `down_and_out_call.py` | 145-line module: implicit FD + Thomas algorithm for a continuously monitored down-and-out call (constant-vol Black–Scholes) |
| `README.md` | First-principles explainer of SDE → Itô → hedge → PDE → FD → TDMA |
| `CLAUDE.md`, `session_start.md` | Reference material about the separate `pricelib` repo at `E:\spllib\pricelib`; not this project's docs |
| Packaging | None — no `pyproject.toml`, no package directory, no tests, no CI |
| Git | `main` with zero commits; files staged; no remote |
| Interpreter | `E:\Python\Python311\python.exe` (Python 3.11.0) |

Measured behaviour of the current module (Python 3.11, defaults `n_spots=400`, `n_times=2000`):

- Runs in ~2.4 s per price; the pure-Python Thomas loop is the bottleneck.
- Spot 100, strike 100, r=3%, q=1%, vol=20%, T=1, rebate=0.05:
  - KO call, B=80: `8.74744453`
  - Vanilla BS call: `8.827321` (implied KI by parity `0.079973`)
  - KO call, B=50: `8.825870`
- Convergence is not yet clean. At B=80, varying `n_spots` over 100/200/400/800 gives `8.7411 / 8.7469 / 8.7474 / 8.7471`; varying `n_times` over 500/1000/2000/4000 gives `8.7453 / 8.7467 / 8.7474 / 8.7478`. The non-monotone ~4e-4 wobble is the payoff kink plus grid realignment, not a converged answer.

### Known issues to fix during packaging

1. **Boundary timing is reversed.** `edge_handling` is called with `tau = (i + 1) * dt`, but the slice being solved at loop index `i` has time remaining `(n_times - i) * dt`. The effect is ~1e-9 at the demo parameters because `Smax = 3 × max(spot, strike)` is far away, but it will matter for high rates, long expiries, or a closer upper boundary. Fix and add a time-step convergence test.
2. **No Rannacher smoothing.** Implicit Euler from a kinked payoff converges at only O(dt); the payoff kink at the strike also degrades delta/gamma. Start with 2–4 half-sized implicit-Euler steps (Rannacher) before the backward march.
3. **Grid dependence is not characterised.** Spot-step refinement is non-monotone. Decide and document: barrier aligned to a grid node (already true), `Smax` multiple, and whether to report a grid-averaged price.
4. **Single product, single boundary treatment.** The upper boundary is the discounted-forward *call* value; puts and up-barriers need their own asymptotics.
5. **No input validation.** Negative vol, barrier on the wrong side of spot, zero expiry and rebate < 0 are all accepted silently.
6. **No greeks.** Only price.
7. **Pure-Python linear solve.** Replace with a compiled routine (see §4).

---

## 2. Scope for v0.1

**In scope**

- **Barrier options**, continuous monitoring, European exercise:
  - down-and-out / up-and-out / down-and-in / up-and-in, call and put
  - cash rebate paid at hit (default) and at expiry (option)
  - barrier on either side of spot, validated
- **Binary (digital) options**, European:
  - cash-or-nothing and asset-or-nothing, call and put
- **Asian options**:
  - geometric average, fixed and floating strike — closed form
  - arithmetic average, fixed and floating strike — Monte Carlo with the geometric Asian as control variate
  - discrete monitoring by default; continuous monitoring as a limit
- **Common market model**: constant `r`, `q`, `vol` (Black–Scholes). One `Market` object shared by all products.
- Price plus first-order greeks (delta, gamma, vega, theta, rho) with documented conventions.

**Explicit non-goals for v0.1** (keeps the first release small): stochastic/local volatility, American/Bermudan exercise, autocallables/snowballs, calibration, credit or counterparty adjustments, term structures.

**v0.2 candidates:** one-touch/no-touch and double-no-touch, discrete barrier monitoring with continuity correction, American barrier options, 2-D ADI solver for arithmetic Asian.

---

## 3. Target public API

Keep the current dataclass style; add a thin product layer. Proposed shape (names are provisional until milestone M1):

```python
from spllib import Market, BarrierOption, DigitalOption, AsianOption

market = Market(rate=0.03, div_yield=0.01, vol=0.20)

opt = BarrierOption(
    spot=100.0, strike=100.0, barrier=80.0, expiry=1.0,
    kind="down-and-out", option_type="call", rebate=0.05,
)
opt.price(market)            # float
opt.greeks(market)           # dict or dataclass: delta, gamma, vega, theta, rho

DigitalOption(spot=100, strike=100, expiry=1, option_type="call",
              payout="cash-or-nothing", cash=1.0).price(market)

AsianOption(spot=100, strike=100, expiry=1, option_type="call",
            average="arithmetic", strike_type="fixed",
            n_fixings=252).price(market)   # MC, seeded
```

API rules:

- Validate inputs at construction (`barrier` on the correct side, `expiry > 0`, `vol >= 0`, rebate >= 0, `n_fixings >= 1`).
- Defaults must be the documented, tested defaults; no hidden global state.
- Pure functions in `engines/` and `analytics/`; product classes only validate and dispatch.
- Greek conventions documented and unit-tested: theta per year or per day, vega per 1 vol point, rho per 1% rate. Pick one convention and state it in the README.

---

## 4. Architecture and package layout

Use a `src/` layout so tests run against the installed package, not the working directory.

```
pyproject.toml
README.md
LICENSE
ROADMAP.md
src/spllib/
  __init__.py            # public exports only
  market.py              # Market dataclass
  products/
    barrier.py
    digital.py
    asian.py
  pde/
    grid.py              # spot grid, Smax rule, barrier alignment
    thomas.py            # tridiagonal solver
    pde_operator.py      # spot coefficients, implicit matrix assembly
    boundary.py          # upper/lower boundary conditions per product
  engines/
    fd.py                # 1-D backward FD engine (barrier, digital)
    mc.py                # path generator + Asian payoff, control variate
  analytics/
    bs.py                # Black–Scholes vanilla and digitals
    barrier.py           # Reiner–Rubinstein closed forms (validation/fast path)
    asian.py             # geometric Asian closed form
  greeks.py              # shared bump-and-revalue helpers / analytic greeks
  _version.py
tests/
  conftest.py
  test_thomas.py
  test_vanilla.py
  test_barrier.py
  test_digital.py
  test_asian.py
  test_validation.py
examples/
  barrier_single.py      # all eight single-barrier kinds + reference check
  digital.py
  asian.py
```

Numerical choices:

- **Linear solver:** default to `scipy.linalg.solve_banded` (compiled, no extra dependency). Keep the Thomas implementation as the reference used in tests. Evaluate `numba` only if profiling shows it is needed; do not make it a hard dependency in v0.1.
- **Time stepping:** θ-scheme, Crank–Nicolson (`theta=0.5`) after 4 half-sized implicit-Euler Rannacher start-up steps. Target relative price error < 1e-4 against analytic references at default settings, and demonstrate monotone-ish convergence in a test. (Pure implicit Euler converges O(dt) and does not reach 1e-4 at a practical `n_times`; `theta=1.0` reproduces it.)
- **Barrier handling:** keep the barrier on a grid node (current approach) for continuous monitoring; document that this is node-based, not an exact boundary-immersion scheme. Revisit if tests against Reiner–Rubinstein show bias above tolerance.
- **Digitals:** price analytically by default; use FD only as a cross-check, because a discontinuous payoff smears badly on a coarse grid.
- **Arithmetic Asian:** Monte Carlo with geometric-Asian control variate, antithetic variates, seeded generator per call (`np.random.default_rng`), and a documented standard error. Do not build a 2-D PDE in v0.1.
- **Greeks:** analytic where the closed form exists; otherwise central differences with documented bump sizes, or pathwise MC for Asian delta/vega. Never mutate shared market state to compute a greek.

---

## 5. Verification strategy

Tests are value-based, with tolerances — not exact float equality (the `pricelib` golden-value approach is deliberately not copied).

1. **Solver unit tests:** Thomas vs `scipy.linalg.solve_banded` on random diagonally dominant tridiagonal systems.
2. **Vanilla sanity:** FD call and put vs Black–Scholes, relative error < 1e-4; put–call parity.
3. **Barrier:**
   - barrier far from spot → vanilla within tolerance;
   - in/out parity: KO + KI = vanilla (rebate = 0);
   - monotonicity in barrier level and rebate;
   - agreement with Reiner–Rubinstein closed forms across a parameter grid;
   - time-step and spot-step convergence tables stored as tests with tolerances.
4. **Digital:** cash-or-nothing vs closed form; FD cross-check on a refined grid; call/put symmetry.
5. **Asian:** geometric closed form vs MC (tight tolerance); arithmetic MC with control variate vs plain MC (variance reduction demonstrated); convergence to geometric as vol → 0.
6. **Validation:** every invalid input raises a clear exception.
7. **Regression:** a small table of documented reference prices, asserted with `pytest.approx` and a stated tolerance.
8. **CI:** run on Python 3.9–3.12, plus lint (ruff or flake8) and `python -m build`.

Definition of done for v0.1: all of the above green, the three `examples/` scripts run, and a wheel installs and prices correctly in a clean virtual environment.

---

## 6. Packaging and release

**Name:** `spllib`. Checked on 2026-12-13: `https://pypi.org/pypi/spllib/json` returns 404, so the name appears unregistered. Re-check immediately before the first upload.

**`pyproject.toml` essentials:**

- build backend: `hatchling` (or `setuptools`; pick one and keep it)
- `name = "spllib"`, `version = "0.1.0"` (static until the API stabilises)
- `requires-python = ">=3.9"`
- dependencies: `numpy`, `scipy`
- optional extras: `plot = ["matplotlib"]`, `dev = ["pytest", "build", "twine", "ruff"]`
- classifiers, project URLs, license expression, `readme = "README.md"`
- include `py.typed` if type hints are shipped

**Release sequence (first time):**

1. `python -m build` → sdist + wheel.
2. `twine check dist/*`.
3. Install the wheel into a fresh venv and run the examples plus the test suite.
4. Upload to TestPyPI (`twine upload --repository testpypi dist/*`), install from TestPyPI in another clean venv.
5. Upload to PyPI, then `pip install spllib` in a clean venv and re-run the smoke test.
6. Tag `v0.1.0` and record the release notes.

**Automation after the first release:** GitHub Actions workflow with PyPI trusted publishing (OIDC), building on tag push. The repo currently has no remote, so choosing the host (GitHub vs Gitee) is an open decision; trusted publishing on PyPI currently assumes GitHub/GitLab/Bitbucket-style OIDC, so GitHub is the path of least friction.

**License:** decide before the first public commit. If any code, text, or design is carried over from `pricelib` (Apache-2.0), the package must ship Apache-2.0 plus the `NOTICE` file. If `spllib` is written independently, MIT is the simpler choice. Recommended default: **Apache-2.0**, because this repo sits next to `pricelib` and shares its domain; it avoids a provenance problem later.

---

## 7. Milestones

### M0 — Freeze the baseline (small)
- Commit the current prototype and docs as the first commit on `main` (done with M1).
- Add `tests/test_thomas.py` and a smoke test asserting the current demo output within a loose tolerance.
- Record the known-issues list from §1 in the repo (this file).
- **Done when:** `pytest` passes on the prototype and the repo has a history.

### M1 — Package skeleton + barrier product
- Create `src/spllib/` layout, `pyproject.toml`, LICENSE, minimal `__init__.py`.
- Move the FD machinery into `pde/`; add `Market`, `BarrierOption`.
- Fix boundary timing, add Rannacher start-up, input validation.
- Replace the solver with `solve_banded`; keep Thomas for tests.
- Implement all barrier kinds for call and put; add rebate handling.
- Add delta/gamma/vega plus finite-difference theta/rho.
- **Done when:** barrier tests in §5 pass, `pip install -e .` works, and the down-and-out example matches the analytic reference within 1e-4.

**Status (2026-12-15): done.** Implemented under `src/spllib` (`market`,
`greeks`, `products/barrier`, `pde/{grid,pde_operator,thomas,boundary}`,
`engines/fd`, `analytics/{bs,barrier}`), tests in `tests/` (148 tests) and
`examples/barrier_single.py`. Choices made during M1:

- θ-scheme, Crank–Nicolson default (`theta=0.5`) with 4 half-step Rannacher
  start-up steps; `theta=1.0` gives implicit Euler.
- Defaults `n_spots=800`, `n_times=1000`, `domain_multiple=2.0`,
  `domain_std=3.0`. The far end of a down-barrier domain is
  `max(domain_multiple, exp(domain_std * vol * sqrt(expiry))) * max(spot, strike)`,
  and `n_spots` is scaled with the domain width. This was needed to keep
  high-`vol*sqrt(expiry)` markets (e.g. vol 0.6, T 2) within tolerance.
- The spot is placed on a grid node whenever that changes the spot step by
  less than 25%; the earlier fixed "10% of intervals" guard disabled alignment
  for barriers close to spot and caused the down-and-in call bias.
- Knock-ins use the vanilla Black–Scholes value at the barrier and a zero
  terminal payoff apart from the barrier node; this keeps in/out parity exact.
- Rebates: `rebate_at="hit"` is the barrier Dirichlet value; `rebate_at="expiry"`
  is a separate `survival_problem` credit. Knock-ins must use `"expiry"`.
- Measured FD vs analytic reference at default settings: worst absolute price
  error 4.5e-5 across the eight kinds for the demo market and stress markets
  (`r=0.2`, `q=0.2`, `vol=0.6`, `T=2`, `T=5`). The demo regression table is
  asserted at `abs=1e-4` in `tests/test_barrier.py`.
- `LICENSE` was set to Apache-2.0 (matching the roadmap's recommended
  default); no `NOTICE` file has been added yet.
- The prototype `down_and_out_call.py` is kept at the repo root as a standalone
  demo of the FD + Thomas recipe and is not imported by the package.

### M2 — Digital options
- Closed-form cash-or-nothing and asset-or-nothing in `analytics/bs.py`.
- `DigitalOption` product with validation.
- FD cross-check tests.
- **Done when:** analytic and FD prices agree within tolerance and the example runs.

### M3 — Asian options
- Geometric Asian closed form (fixed and floating strike).
- Monte Carlo engine with seeded RNG, antithetic variates, geometric control variate, standard error reporting.
- `AsianOption` product, discrete fixings, validation.
- **Done when:** geometric analytic vs MC agrees within 3 standard errors; arithmetic control-variate MC shows variance reduction; example runs.

### M4 — Hardening and docs
- Convergence study recorded in tests; defaults justified.
- README: install, quick start, formulas/conventions, greeks table, limitations.
- Examples for each product family.
- CI matrix 3.9–3.12 + lint + build.
- **Done when:** CI is green and the README quick start works from a clean venv.

### M5 — Publish
- Version 0.1.0, changelog, tag.
- TestPyPI dry run, clean-venv install, PyPI upload, post-release smoke test.
- **Done when:** `pip install spllib` installs the released version and the quick start runs.

---

## 8. Open decisions

| Decision | Recommended default |
|---|---|
| License | Apache-2.0 (safe if anything derives from `pricelib`) |
| Barrier monitoring | Continuous for v0.1; discrete in v0.2 |
| Asian monitoring | Discrete fixings (`n_fixings`, default 252) |
| Arithmetic Asian method | MC + geometric control variate |
| Rebate convention | Cash paid at hit; expiry-paid rebate as an option |
| Greek conventions | Theta per year, vega per 1 vol point, rho per 1% rate; documented in README |
| Solver | `scipy.linalg.solve_banded`; Thomas kept as test reference |
| Repo host / CI | GitHub + PyPI trusted publishing |
| Python floor | 3.9 |

Resolve these before M1 starts; each affects public API or test baselines.

---

## 9. Release plan (updated 2026-12-16)

M5 principles now apply to every release: before each upload, run the M4
hardening/docs checklist (tests, convergence, README, examples, lint, CI,
build, clean-venv install), dry-run on TestPyPI, then upload to PyPI and tag.

| Version | Content |
|---|---|
| `0.0.1` | M1 — single-barrier options (**released 2026-12-19**) |
| `0.0.2` | Double-barrier options |
| `0.0.3` | M2 — digital options |
| `0.0.4` | M3 — Asian options |

Versions use three-digit patch (`0.0.x`) rather than `0.01` because PEP 440
normalises `0.01` to `0.1`.
