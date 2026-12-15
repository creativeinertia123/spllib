"""
Price a down-and-out call with finite-difference method.

1. PDE is marched backward on a spot grid that starts at the
barrier.
2. Each time step is a tridiagonal system solved with the Thomas algorithm. 

Checks used:
  - barrier far below spot  -> price converges to the vanilla BS price
  - in/out parity           -> vanilla - KO = KI 
"""

from dataclasses import dataclass

import numpy as np
from scipy.stats import norm


@dataclass
class Contract:
    spot: float
    strike: float
    barrier: float
    rebate: float = 0.05
    expiry: float = 1.0 # time to maturiy (in years)


@dataclass
class Market:
    rate: float        # r
    div_yield: float   # q
    vol: float         # constant vol

def thomas(lower, diag, upper, rhs):
    """
    1. Solve equations where each value is connected to its neighbors
    2. First pass: simplification
    3. Second pass: finds the answer from right to left
    """
    n = len(diag)
    sec_diag = np.empty(n)
    third_diag = np.empty(n)

    beta = diag[0]
    sec_diag[0] = upper[0] / beta
    third_diag[0] = rhs[0] / beta
    for i in range(1, n):
        beta = diag[i] - lower[i - 1] * sec_diag[i - 1]
        if i < n - 1:
            sec_diag[i] = upper[i] / beta
        # Adjust the rhs value for this row    
        third_diag[i] = (rhs[i] - lower[i - 1] * third_diag[i - 1]) / beta
    x = np.empty(n)
    x[-1] = third_diag[-1]
    for i in range(n - 2, -1, -1):
        x[i] = third_diag[i] - sec_diag[i] * x[i + 1]
    return x


def spot_coefficients(S, market, dS):
    # dv as option_val
    # BS Greeks: delta = dV/dS, gamma = d^2V/dS^2. 
    # PDE: dV/dt + 0.5*vol^2*S^2*gamma + (r-q)*S*delta - r*V = 0
    delta = (market.rate - market.div_yield) * S / dS
    gamma = market.vol**2 * S**2 / dS**2

    lower = 0.5 * (gamma - delta)
    center = -gamma - market.rate
    upper = 0.5 * (gamma + delta)
    return lower, center, upper


def terminal_payoff(S, contract):
    """Expiry 
    1. ordinary call payoff above the barrier
    2. rebate when the barrier is hit
    """
    payoff = np.maximum(S - contract.strike, 0.0)
    payoff[S <= contract.barrier] = contract.rebate
    return payoff


def edge_handling(Smax, tau, market, contract):
    """
    1. Functionally equivalence speaking, Deep ITM call = discounted forward, once spot is far above the strike
    """
    forward = Smax * np.exp(-market.div_yield * tau) - contract.strike * np.exp(-market.rate * tau)
    return max(forward, 0.0)


def price_down_and_out_call(contract, market, n_spots=400, pin_risk=3, n_times=2000):
    """
    1. Solve the implicit FD method for a down-and-out call with rebates
    2. Returns the price at contract.spot
    """
    Smax = pin_risk * max(contract.spot, contract.strike)
    S = np.linspace(contract.barrier, Smax, n_spots + 1)
    dS = S[1] - S[0]
    dt = contract.expiry / n_times

    lower, center, upper = spot_coefficients(S[1:-1], market, dS)

    # Left-hand matrix : constant in time, built once
    lhs_lower = -dt * lower[1:]
    lhs_diag = 1.0 - dt * center
    lhs_upper = -dt * upper[:-1]

    values = terminal_payoff(S, contract)

    for i in range(n_times - 1, -1, -1):
        tau = (n_times - i) * dt  # time remaining at the earlier slice
        boundary = np.zeros(n_spots - 1)
        boundary[0] = dt * lower[0] * contract.rebate
        boundary[-1] = dt * upper[-1] * edge_handling(Smax, tau, market, contract)
        rhs = values[1:-1] + boundary
        values[1:-1] = thomas(lhs_lower, lhs_diag, lhs_upper, rhs)
        values[0] = contract.rebate
        values[-1] = edge_handling(Smax, tau, market, contract)

    return float(np.interp(contract.spot, S, values))

def blackscholes_call(spot, strike, rate, div_yield, vol, expiry):
    """
    1. Closed-form vanilla call
    2. As a check, the down-and-out call price converges to this when the barrier is far below the spot
    """
    sd = vol * np.sqrt(expiry)
    d1 = (np.log(spot / strike) + (rate - div_yield + 0.5 * vol**2) * expiry) / sd
    d2 = d1 - sd
    return (spot * np.exp(-div_yield * expiry) * norm.cdf(d1) - strike * np.exp(-rate * expiry) * norm.cdf(d2))


if __name__ == "__main__":
    market = Market(rate=0.03, div_yield=0.01, vol=0.20)
    contract = Contract(spot=100.0, strike=100.0, barrier=80.0, rebate=0.05)

    ko = price_down_and_out_call(pin_risk=3, contract=contract, market=market, n_spots=500, n_times=2000)
    vanilla = blackscholes_call(contract.spot, contract.strike, market.rate,
                                market.div_yield, market.vol, contract.expiry)
    ko_far = price_down_and_out_call(pin_risk=3, contract=Contract(spot=100.0, strike=100.0, barrier=50.0, rebate=0.05), market=market, n_spots=500, n_times=2000)

    print(f"KO call (B=80):        {ko:.6f}")
    print(f"Vanilla call (BS):     {vanilla:.6f}")
    print(f"Implied KI (parity):   {vanilla - ko:.6f}")
    print(f"KO call (B=50):        {ko_far:.6f}")