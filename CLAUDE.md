# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`pricelib` is an open-source financial derivatives pricing library in Python (Apache 2.0, Galaxy Technologies / 上海凌瓴科技). It prices Chinese OTC **equity** structured products: vanilla, barrier ("shark-fin"/鲨鱼鳍), autocallables ("snowball"/雪球 and its variants, "phoenix"/凤凰), digital, Asian, and accumulator structures.

- Comments, docstrings, and commit messages are in **Chinese** — match that style.
- Public API is `from pricelib import *`; the whole library is reachable through star-imports that re-export each subpackage.
- Version is `1.2.0.3` in `setup.py`; published on PyPI and Gitee (`gitee.com/lltech/pricelib`).
- `docs/` holds only images/screenshots; the canonical usage reference is `examples/<category>/` (each demo's `run()` shows end-to-end usage) plus `README.md`.

## Git & contribution

Remote is Gitee (`gitee.com/lltech/pricelib`), not GitHub. Commit subjects use conventional-commit prefixes with Chinese descriptions — e.g. `feat:`, `bugfix:`, `docs:`, `revert:` — match that style.

## Environment / setup

The repo (code + `.git`) lives at `E:\spllib\pricelib`, accessed here through WSL2 as `/mnt/e/spllib/pricelib`. This `CLAUDE.md` currently sits at `E:\spllib\spllib\` (`/mnt/e/spllib/spllib/`); if you relocate the code there, update the paths below. The checked-in `.vscode/settings.json` points at the Windows interpreter `E:\Python\Python311\python.exe`; the WSL Python may not have the pinned dependencies installed (e.g. `importlib_metadata` is often missing and blocks import).

```bash
pip install -e .[dev,plot]   # editable install + pytest/flake8/pylint + matplotlib/plotly
pytest                       # run the full test suite
pytest tests/option/test_vanillas.py::test_vanilla_demo   # run a single test
flake8 pricelib              # static check (config in .flake8, excludes tests/examples/__init__)
pylint pricelib              # static check (config in .pylintrc)
```

Dependencies are tightly pinned in `setup.py`: `numpy`, `numba`, `scipy`, `pandas`, `rocket-fft`, `importlib-metadata`, `requests`. Python 3.8–3.12 supported. `numba` is used with `@njit(cache=True)` everywhere — see the caching gotcha below.

## Architecture

The library is built on a **three-layer strategy pattern**. A `Product` holds trade parameters; a `PricingEngine` holds a stochastic process plus numerical-method parameters; the process holds market data. The three are decoupled and swappable at runtime:

```
Product (OptionBase)          e.g. VanillaOption, StandardSnowball, Phoenix
   └─ set_pricing_engine(engine)
PricingEngine (PricingEngineBase)   e.g. AnalyticVanillaEuEngine, FdmSnowBallEngine, MCVanillaEngine
   └─ .process (StochProcessBase)
StochProcess (StochProcessBase)     e.g. GeneralizedBSMProcess, HestonProcess
   └─ .spot / .interest / .div / .vol   (Observables: SimpleQuote, ConstantRate, BlackConstVol, LocalVolSurface)
```

The single dispatch contract: a product's `price()` calls `self.engine.calc_present_value(prod=self, t=..., spot=...)`. Every concrete engine implements `calc_present_value`; the engine reads product fields (strike, barriers, coupons, observation dates) to compute PV. This is the seam where new products and engines plug in.

Key files that define the contracts (read these before extending anything):

- `pricelib/common/product_base/option_base.py` — `OptionBase`. Defines `set_pricing_engine`, `price`, and the 5 greeks + `pv_and_greeks()`. Greek methods **try the engine's own implementation first and fall back to finite differences** via `price()` perturbations, so an engine only *needs* `calc_present_value`; greeks are optional.
- `pricelib/common/pricing_engine_base/engine_base.py` — `PricingEngineBase`. Constructor accepts either a `stoch_process` **or** all four of `s, r, q, vol` (builds a default BSM process); raises if only some of `s,r,q,vol` are given. Declares abstract `calc_present_value`.
- `pricelib/common/processes/stoch_process.py` — `StochProcessBase` abstract: `evolve`, `drift`, `diffusion`, `get_fn_pde_coef`.
- `pricelib/common/processes/bsm_process.py` — `GeneralizedBSMProcess` (dS/S = (r−q)dt + vol·dW). `get_fn_pde_coef` returns `(a,b,c) = (vol², r−q, r)` — the coefficients consumed by the FDM grid.
- `pricelib/common/utilities/enums.py` — all shared enums (`CallPut`, `ExerciseType`, `EngineType`, `ProcessType`, `StatusType`, `BarrierType`, `RandsMethod`, `QuadMethod`, …).

### Engine hierarchy

Five engine base classes, one per numerical method, each with its own method parameters and process restrictions:

| Base (`pricing_engine_base/`) | Concrete engines live in | Vol model support | Restriction |
|---|---|---|---|
| `AnalyticEngine` | `pricing_engines/analytic_engines/` | constant | closed-form |
| `McEngine` | `pricing_engines/mc_engines/` | constant, local, Heston | any |
| `FdmEngine` | `pricing_engines/fdm_engines/` | constant, local | 1-D BSM only (`assert` in `set_stoch_process`) |
| `QuadEngine` | `pricing_engines/integral_engines/` | constant | 1-D BSM only |
| `BiTreeEngine` | `pricing_engines/tree_engines/` | constant | 1-D BSM only |

Method params: MC (`n_path`, `rands_method`, `antithetic_variate`, `ld_method`, `seed`), FDM (`s_step`, `n_smax`, `fdm_theta`), Quad (`quad_method`, `n_points`), Tree (`tree_branches`). The FDM solver uses the Thomas/TDMA algorithm (`TDMA_ldu_jit`) on tridiagonal systems; the Quad engine uses FFT convolution (`fft_convolve_jit`) via `rocket-fft`/`numpy.fft`.

### Product conventions

Products live under `pricelib/products/` grouped by type: `vanilla/`, `digital/`, `barrier/`, `asian/`, `autocallable/` (the large one — snowball variants, phoenix, FCN, DCN), `accurals/`, plus a standalone `cashflow.py`. Each product's `__init__` accepts either `maturity` **or** `start_date`/`end_date` (not both), and either an `engine` **or** `s,r,q,vol` to auto-build a default engine. Time defaults: `trade_calendar=CN_CALENDAR`, `annual_days=AnnualDays.N365`, `t_step_per_year=243`.

### Design patterns to be aware of

- **Observer/Observable** (`common/utilities/patterns.py`): market data (`SimpleQuote`, `ConstantRate`, `BlackConstVol`, `LocalVolSurface`) are `Observable`s. A `StochProcess` is both `Observer` (watches its market data) and `Observable` (watched by engines). The MC engine observes the process and sets a "reset paths" flag on any market-data change, invalidating cached random numbers/paths — mutating e.g. `process.vol.volval` triggers recomputation automatically.
- **Caching**: `HashableArray` (a hashable `np.ndarray` subclass) lets array arguments work with `functools.lru_cache`. FDM/Quad cache coefficient matrices and intermediate results heavily.
- **numba JIT**: `@njit(cache=True, fastmath=True)` decorates the hot loops (`evolve_bs`, `TDMA_ldu_jit`, `step_backward_jit`, `fft_convolve_jit`).

## Adding a new product or engine

The README markets the library as extensible; the pattern is uniform.

- **New product**: subclass `OptionBase`; implement `set_pricing_engine` (usually just `self.engine = engine` + a log line), `__repr__`, and `price()` (validate + delegate to `self.engine.calc_present_value`). Add a demo under `examples/<category>/` with a `run()` method returning a `DataFrame`, then import the product in its category `__init__.py`.
- **New engine**: subclass the matching base class, set `engine_type`, implement `calc_present_value(prod, t, spot)`, and (optionally) `delta/gamma/vega/theta/rho/pv_and_greeks` if a closed-form/analytic method is available. Import it in the matching `pricing_engines/<method>_engines/__init__.py`.
- Use `@time_this` on `price()` for the standard timing log line.

## Testing

Tests are **golden-value regression tests**, not property tests. `tests/conftest.py` installs a global evaluation date and a `init_bsm_process(...)` helper; each test calls a demo's `run()` and asserts exact float equality against a hardcoded `DataFrame` (`assert_frame_equal(..., check_dtype=True)`). Adding/altering a pricing engine or product usually means updating these expected values. Test data CSVs live in `tests/resources/`.

## Gotchas

- **Global evaluation date is module-global state**: `set_evaluation_date()` / `global_evaluation_date()` in `common/time/__init__.py` affect all pricing. Tests set it explicitly; forgetting to means "today" is used, which shifts time-dependent results slightly.
- **`from pricelib import *` triggers a network call** on import: `check_for_updates('pricelib')` queries PyPI. It fails gracefully offline but logs an error and adds latency.
- **numba cache invalidation**: after moving/renaming the package directory, stale `__pycache__` numba artifacts cause import errors — delete `__pycache__` dirs and rerun.
- **`importlib_metadata` (the backport) is used instead of stdlib `importlib.metadata`** in `pricelib/__init__.py`, so it must be installed even on Python 3.12.
- **Price/barrier scale must be consistent**: inputs are either all percentage (relative to `s0`) or all absolute — do not mix.
- **Chinese trading calendar is hardcoded** year-by-year in `common/time/calendars.py` through 2026 (holidays predicted past 2024); beyond that, dates fall back to weekday logic only.
- **Greeks conventions are normalized** (v1.2.0): theta and rho are ×1%, vega is ÷365. Don't "fix" the magnitude without checking `README.md` §3.1's table.
- **`assert` guards process validation**: FDM/Quad/Tree restrict to 1-D BSM via `assert` (see `pricelib/common/pricing_engine_base/pde_engine_base.py`, `quad_engine_base.py`). Running under `python -O` strips these, silently allowing unsupported processes. See "Known engine improvement areas".
- **`fastmath=True` vs. golden tests**: the numba `@njit(fastmath=True)` hot loops permit FP reassociation / assume no NaN, yet tests assert *exact* float equality. A numba/numpy version bump that changes `fastmath` codegen can silently break golden values — re-baseline deliberately, not blindly.

## Known engine improvement areas

Identified issues in the pricing-engine layer (not yet fixed). Apply deliberately and re-baseline the golden tests afterward.

- **`assert` guards process support** — `pricelib/common/pricing_engine_base/pde_engine_base.py` and `quad_engine_base.py` use `assert stoch_process.process_type == ProcessType.BSProcess1D` to limit FDM/Quad to 1-D BSM, while `PricingEngineBase.set_stoch_process` does no validation. Prefer a `supported_process_types` class attribute validated in the base (raising `TypeError`); `assert` is stripped under `python -O`.
- **MC RNG is global state** — `mc_engine_base.py` calls `np.random.seed(self.seed)` and `np.random.shuffle(...)`, mutating the *global* numpy RNG instead of a per-engine generator. Two engines with different seeds interfere and it's not thread-safe. Use a per-engine `np.random.default_rng(seed)`.
- **`seed=0` default** — every MC engine defaulting to `seed=0` yields identical paths and compounds the interference above. Consider `seed=None` → derive a seed (re-baseline tests).
- **MC path loop isn't jitted** — `mc_engine_base.py:_regenerate_paths` steps through paths in Python (`for step ...: self.process.evolve(...)`); this is the MC hot spot. Vectorize or `@njit` the loop (the inner `evolve_bs` is already jitted).
- **FDM greeks re-solve the whole grid** — `pde_engine_base.py` `vega`/`rho`/`pv_and_greeks` mutate `process.vol.volval` / `process.interest.data` and re-run `calc_present_value` (two extra solves in `pv_and_greeks`). This fires the Observer notification (potentially invalidating other engines watching the same process) and the save/restore is not exception-safe. delta/gamma are already grid-analytic; vega/rho could be too.
- **`lru_cache` + `nb.njit` stacked** — `quad_engine_base.py:get_quad_vector` is both `@lru_cache` and `@nb.njit`; numba already caches compiled specializations, so drop one of the two.
- **Heston variance floor** — `mc_engine_base.py:_regenerate_paths` floors variance with `np.maximum(self.var_paths, 0)` (partial truncation), a known-bias fix. Decide/document truncation vs. reflection, since it shifts MC prices on high-vol paths.
