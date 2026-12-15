"""Closed-form Black-Scholes prices and greeks for European vanillas.

Used both as a product in its own right and as the far-from-barrier limit the
finite-difference engine is validated against.
"""

from __future__ import annotations

import math

from ..greeks import Greeks
from ..market import Market

_OPTION_TYPES = ("call", "put")
_SQRT_2 = math.sqrt(2.0)
_INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)


def _cdf(x: float) -> float:
    # math.erfc is ~1000x cheaper than scipy.stats.norm.cdf on scalars, which
    # matters because boundary conditions evaluate it at every time step.
    return 0.5 * math.erfc(-x / _SQRT_2)


def _pdf(x: float) -> float:
    return _INV_SQRT_2PI * math.exp(-0.5 * x * x)


def _check_option_type(option_type: str) -> None:
    if option_type not in _OPTION_TYPES:
        raise ValueError(f"option_type must be one of {_OPTION_TYPES}, got {option_type!r}")


def d1_d2(spot: float, strike: float, expiry: float, market: Market) -> tuple[float, float]:
    """Black-Scholes ``d1`` and ``d2`` for the given market and terms."""
    sd = market.vol * math.sqrt(expiry)
    if sd == 0.0:
        raise ValueError("d1/d2 are undefined at zero volatility; use price() instead")
    d1 = (math.log(spot / strike) + (market.carry + 0.5 * market.vol**2) * expiry) / sd
    return d1, d1 - sd


def price(option_type: str, spot: float, strike: float, expiry: float, market: Market) -> float:
    """Black-Scholes price of a European call or put."""
    _check_option_type(option_type)
    disc_r = math.exp(-market.rate * expiry)
    disc_q = math.exp(-market.div_yield * expiry)
    sd = market.vol * math.sqrt(expiry)
    if sd == 0.0:
        forward = spot * disc_q - strike * disc_r
        return max(forward, 0.0) if option_type == "call" else max(-forward, 0.0)
    d1, d2 = d1_d2(spot, strike, expiry, market)
    if option_type == "call":
        return spot * disc_q * _cdf(d1) - strike * disc_r * _cdf(d2)
    return strike * disc_r * _cdf(-d2) - spot * disc_q * _cdf(-d1)


def greeks(option_type: str, spot: float, strike: float, expiry: float, market: Market) -> Greeks:
    """Closed-form greeks, in the library conventions (see ``Greeks``)."""
    _check_option_type(option_type)
    disc_r = math.exp(-market.rate * expiry)
    disc_q = math.exp(-market.div_yield * expiry)
    sd = market.vol * math.sqrt(expiry)
    if sd == 0.0:
        delta = disc_q if option_type == "call" else -disc_q
        return Greeks(delta=delta, gamma=0.0, vega=0.0, theta=0.0, rho=0.0)
    d1, d2 = d1_d2(spot, strike, expiry, market)
    pdf = _pdf(d1)
    gamma = disc_q * pdf / (spot * sd)
    vega = spot * disc_q * pdf * math.sqrt(expiry)
    decay = -spot * disc_q * pdf * market.vol / (2.0 * math.sqrt(expiry))
    if option_type == "call":
        delta = disc_q * _cdf(d1)
        theta = decay - market.rate * strike * disc_r * _cdf(d2) + market.div_yield * spot * disc_q * _cdf(d1)
        rho = strike * expiry * disc_r * _cdf(d2)
    else:
        delta = -disc_q * _cdf(-d1)
        theta = decay + market.rate * strike * disc_r * _cdf(-d2) - market.div_yield * spot * disc_q * _cdf(-d1)
        rho = -strike * expiry * disc_r * _cdf(-d2)
    return Greeks(
        delta=delta,
        gamma=gamma,
        vega=vega * 0.01,
        theta=theta,
        rho=rho * 0.01,
    )


def implied_vol(price_: float, option_type: str, spot: float, strike: float, expiry: float, market: Market) -> float:
    """Volatility implied by a price, solved on the ``Market`` rate/div yield."""
    _check_option_type(option_type)
    lo, hi = 1e-6, 5.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if price(option_type, spot, strike, expiry, market.with_vol(mid)) < price_:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi)


