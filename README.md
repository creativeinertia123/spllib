# spllib

`src/spllib` is the installable package (M1: single-barrier options, continuous
monitoring, European exercise).

```bash
pip install spllib          # from PyPI
# or, for development, from the repository root:
pip install -e ".[dev]"
python examples/barrier_single.py
python -m pytest
```

```python
from spllib import Market, BarrierOption

market = Market(rate=0.03, div_yield=0.01, vol=0.30)
option = BarrierOption(spot=100, strike=100, barrier=80, expiry=1.0,
                       kind="down-and-out", option_type="call")
option.price(market)            # float
option.price_and_greeks(market) # (price, Greeks)
```

Barrier kinds: `down-and-out`, `up-and-out`, `down-and-in`, `up-and-in`, each
as `call` or `put`. Rebates are cash, paid at the hit (`rebate_at="hit"`,
default for knock-outs) or at expiry (`rebate_at="expiry"`; the only option
for knock-ins).

Numerical method: θ-scheme in time with Crank–Nicolson (`theta=0.5`, the
default) after four half-sized implicit-Euler Rannacher start-up steps; uniform
spot grid with the barrier on a boundary node; linear solves by
`scipy.linalg.solve_banded`. Defaults: `n_spots=800`, `n_times=1000`; the far
end of a down-barrier domain is `max(domain_multiple,
exp(domain_std * vol * sqrt(expiry))) * max(spot, strike)` with
`domain_multiple=2`, `domain_std=3`, and `n_spots` is refined in proportion
when the diffusion-widened domain exceeds the nominal width. With those
settings all eight kinds agree with the analytic reference to ~5e-5 in price
units across the markets tested in `tests/test_barrier.py`.

Greeks (see `spllib/greeks.py`): delta and gamma from the solution spline at
the spot; theta from the Black–Scholes PDE identity; vega per 1 volatility
point (central difference, 1 vol-point bump); rho per 1% rate (central
difference, 0.5% bump). The engine is differentiated backward: greek bumps
re-solve the PDE.

Limitations: constant `r`, `q`, `vol`; continuous monitoring; the barrier is
node-based, not a boundary-immersion scheme; up-barrier domains are `[0,
barrier]`, so a barrier very far above spot needs proportionally more nodes.

## Formulas and conventions

Under Black–Scholes with constant rate `r`, dividend yield `q` and volatility
`vol`, the option value `V(S, t)` satisfies

```
∂V/∂t + ½·vol²·S²·∂²V/∂S² + (r − q)·S·∂V/∂S − r·V = 0
```

with terminal payoff `max(S − K, 0)` for a call and `max(K − S, 0)` for a put.
At the barrier `B`, a knock-out pays the rebate and a knock-in receives the
vanilla Black–Scholes value (so knock-out + knock-in = vanilla). A rebate
paid at expiry is the barrier-hitting survival probability times the rebate.
The far end of a down-barrier domain uses the discounted-forward call value
for a call and zero for a put.

Greeks are returned in a `Greeks` named tuple:

| Greek | Definition | Convention |
|---|---|---|
| `delta` | ∂V/∂S | per 1 unit of spot, from the solution spline |
| `gamma` | ∂²V/∂S² | per 1 unit of spot², from the solution spline |
| `theta` | ∂V/∂t | value change per year (from the PDE identity) |
| `vega` | ∂V/∂vol | change per 1 volatility point (central bump ±0.01) |
| `rho` | ∂V/∂r | change per 1% rate (central bump ±0.005) |

# Prototype demo

`down_and_out_call.py` at the repo root is the original standalone script. It
imports only `numpy` and `scipy` and contains the whole recipe in one file:
contract and market inputs, the Black–Scholes operator coefficients, explicit
terminal payoff, implicit Euler stepping and the Thomas tridiagonal solver for
a down-and-out call. Run `python down_and_out_call.py`; the package's
`src/spllib` layout generalises the same steps to all eight single-barrier
kinds.

## First Principles

1. SDE: the model of how the stock moves.
2. Itô: turns dV (option value) into `theta·dt + delta·dS + ½·gamma·(dS)²`. We model dV as the option value, as a function of (S, t)  
3. Hedge: cancels dS, kills μ. No-arb: remainder must earn r. Result: the PDE.    
4. FD: replaces the PDE's derivatives with differences. Now each grid node is one equation; the whole grid per time step is a tridiagonal system.
5. TDMA: solves that system per time step, marching backwards from the payoff.

## Quick TDMA explainer
The prototype's default `n_spots = 400` means 400+1 grid points (including the barrier and boundry). The unknowns are the 399 interior points, so each time step solves a 399 × 399 system, where the coefficients are the lower, center, and upper diagonals of the tridiagonal matrix. The system is: `aᵢ Vᵢ₋₁ + bᵢ Vᵢ + cᵢ Vᵢ₊₁ = rhsᵢ`, where Vᵢ₋₁, Vᵢ, Vᵢ₊₁ are the unknowns at the interior grid points. The Thomas algorithm solves this system in linear time by first eliminating the lower diagonal (forward pass) and then recovering the solution (backward pass).

# Pricers
## Down-and-out series

### 1. Contract and market inputs

`Contract` stores the option and barrier terms. `expiry` is measured in years;
`rebate` is the cash amount paid if the barrier is hit. In this script, the
default rebate is `0.05`. `Market` stores the Black–Scholes inputs.

```python
@dataclass
class Contract:
    spot: float
    strike: float
    barrier: float
    rebate: float = 0.05
    expiry: float = 1.0


@dataclass
class Market:
    rate: float
    div_yield: float
    vol: float
```

### 2. Tridiagonal solver

The finite-difference discretization produces a tridiagonal linear system at
each time step. `thomas` solves it in linear time: a forward pass eliminates
the lower diagonal, then a backward pass recovers the solution.

```python
def thomas(lower, diag, upper, rhs):
    n = len(diag)
    c_prime = np.empty(n - 1)
    d_prime = np.empty(n)
    beta = diag[0]
    c_prime[0] = upper[0] / beta
    d_prime[0] = rhs[0] / beta
    for i in range(1, n):
        beta = diag[i] - lower[i - 1] * c_prime[i - 1]
        if i < n - 1:
            c_prime[i] = upper[i] / beta
        d_prime[i] = (rhs[i] - lower[i - 1] * d_prime[i - 1]) / beta
    x = np.empty(n)
    x[-1] = d_prime[-1]
    for i in range(n - 2, -1, -1):
        x[i] = d_prime[i] - c_prime[i] * x[i + 1]
    return x
```

### 3. Discretized Black–Scholes operator

On the spot grid, central differences approximate the first and second
derivatives with respect to spot. These coefficients form the lower, center,
and upper diagonals of the discrete PDE operator.

```python
def spot_coefficients(S, market, dS):
    delta = (market.rate - market.div_yield) * S / dS
    gamma = market.vol**2 * S**2 / dS**2
    lower = 0.5 * (gamma - delta)
    center = -gamma - market.rate
    upper = 0.5 * (gamma + delta)
    return lower, center, upper
```

### 4. Expiry payoff and upper boundary

At expiry, a call pays `max(S - strike, 0)`. At or below the barrier, the
payoff is replaced by the rebate. At the upper edge of the computational grid,
the code approximates the value by the discounted forward-call expression.

```python
def terminal_payoff(S, contract):
    payoff = np.maximum(S - contract.strike, 0.0)
    payoff[S <= contract.barrier] = contract.rebate
    return payoff


def edge_handling(Smax, tau, market, contract):
    forward = (Smax * np.exp(-market.div_yield * tau)
               - contract.strike * np.exp(-market.rate * tau))
    return max(forward, 0.0)
```

### 5. Build the grid and implicit system

`price_down_and_out_call` creates a uniform spot grid from the barrier to
`Smax`, and divides the expiry into equal time steps. The terminal payoff
initializes the values. The implicit scheme uses the matrix
`I - dt * A`; because its coefficients do not change over time, its three
diagonals are assembled once before stepping backward.

```python
Smax = smax_multiple * max(contract.spot, contract.strike)
S = np.linspace(contract.barrier, Smax, n_spots + 1)
dS = S[1] - S[0]
dt = contract.expiry / n_times

lower, center, upper = spot_coefficients(S[1:-1], market, dS)
lhs_lower = -dt * lower[1:]
lhs_diag = 1.0 - dt * center
lhs_upper = -dt * upper[:-1]
values = terminal_payoff(S, contract)
```

### 6. March backward to the valuation date

Each iteration solves for the interior grid values at the previous time slice.
The rebate is imposed at the barrier, and `edge_handling` supplies the upper
boundary. After the last time step, linear interpolation returns the price at
the contract's spot.

```python
for i in range(n_times - 1, -1, -1):
    tau = (i + 1) * dt
    boundary = np.zeros(n_spots - 1)
    boundary[0] = dt * lower[0] * contract.rebate
    boundary[-1] = dt * upper[-1] * edge_handling(
        Smax, tau, market, contract)
    rhs = values[1:-1] + boundary
    values[1:-1] = thomas(lhs_lower, lhs_diag, lhs_upper, rhs)
    values[0] = contract.rebate
    values[-1] = edge_handling(Smax, tau, market, contract)

price = float(np.interp(contract.spot, S, values))
```

### 7. Reference price and checks

`blackscholes_call` calculates the closed-form vanilla call price. The
`__main__` block compares the barrier option with that reference, checks
in/out parity by reporting `vanilla - ko`, and prices a second option with a
lower barrier to check convergence toward the vanilla value.
