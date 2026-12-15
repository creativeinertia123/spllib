"""Exact single-barrier reference prices (continuous monitoring, no rebate).

The reference is built from the exact joint density of the terminal log return
and the running extremum, so a single quadrature covers every combination of
barrier side, strike position and option type without case-splitting.

With ``x = log(S_T / S_0)``, drift ``nu = (r - q) - vol^2 / 2``, horizon
``s = vol * sqrt(T)`` and barrier level ``L = log(H / S_0)``, the density of
``(x, no hit)`` for a down barrier (``x > L``) and an up barrier (``x < L``) is

    f_nu(x) - exp(2 nu L / vol^2) * f_-nu(2L - x)

where ``f_nu`` is the normal density of ``N(nu T, s^2)``. Integrating the
density gives the survival probability; its reflected term carries the drift
``-nu``, which is what makes the reflection exact for drifted Brownian motion.

Knock-in prices follow from in/out parity, which holds exactly when no rebate
is paid.
"""

from __future__ import annotations

import math

from scipy.integrate import quad
from scipy.stats import norm

from ..market import Market
from . import bs

_SQRT_2PI = math.sqrt(2.0 * math.pi)
_SIDES = ("down", "up")
_OPTION_TYPES = ("call", "put")


def _log_density(x: float, drift: float, sd: float) -> float:
    z = (x - drift) / sd
    return math.exp(-0.5 * z * z) / (sd * _SQRT_2PI)


def parse_kind(kind: str) -> tuple[str, bool]:
    """Split ``"down-and-out"`` into ``("down", True)`` (``True`` means out)."""
    parts = kind.split("-and-")
    if len(parts) != 2 or parts[0] not in _SIDES or parts[1] not in ("in", "out"):
        raise ValueError(f"unknown barrier kind {kind!r}")
    return parts[0], parts[1] == "out"


def no_hit_probability(side: str, spot: float, barrier: float, expiry: float, market: Market) -> float:
    """Risk-neutral probability that the barrier is never touched before expiry."""
    if market.vol <= 0.0:
        raise ValueError("survival probability requires positive volatility")
    T = expiry
    sd = market.vol * math.sqrt(T)
    nu = market.carry - 0.5 * market.vol**2
    level = math.log(barrier / spot)
    weight = math.exp(2.0 * nu * level / market.vol**2)
    if side == "down":
        return float(norm.cdf((-level + nu * T) / sd) - weight * norm.cdf((level + nu * T) / sd))
    if side == "up":
        return float(norm.cdf((level - nu * T) / sd) - weight * norm.cdf((-level - nu * T) / sd))
    raise ValueError(f"side must be one of {_SIDES}, got {side!r}")


def knock_out_price(
    side: str,
    option_type: str,
    spot: float,
    strike: float,
    barrier: float,
    expiry: float,
    market: Market,
) -> float:
    """Reference price of a European knock-out, continuous monitoring, no rebate."""
    if side not in _SIDES:
        raise ValueError(f"side must be one of {_SIDES}, got {side!r}")
    if option_type not in _OPTION_TYPES:
        raise ValueError(f"option_type must be one of {_OPTION_TYPES}, got {option_type!r}")
    if market.vol <= 0.0:
        raise ValueError("barrier reference prices require positive volatility")
    if expiry <= 0.0:
        raise ValueError("expiry must be positive")

    sigma = market.vol
    T = expiry
    sd = sigma * math.sqrt(T)
    nu = market.carry - 0.5 * sigma**2
    level = math.log(barrier / spot)
    k = math.log(strike / spot)
    weight = math.exp(2.0 * nu * level / sigma**2)
    disc = math.exp(-market.rate * T)

    if option_type == "call":
        def payoff(x: float) -> float:
            return spot * math.exp(x) - strike
    else:
        def payoff(x: float) -> float:
            return strike - spot * math.exp(x)

    def integrand(x: float) -> float:
        free = _log_density(x, nu * T, sd)
        reflected = _log_density(2.0 * level - x, -nu * T, sd)
        return payoff(x) * (free - weight * reflected)

    cut = 12.0 * sd
    if side == "down":
        if option_type == "call":
            lo, hi = max(level, k), max(level, k) + cut
        else:
            lo, hi = level, k
    else:
        if option_type == "call":
            lo, hi = k, level
        else:
            hi, lo = min(level, k), min(level, k) - cut
    if hi <= lo:
        return 0.0
    value, _ = quad(integrand, lo, hi, epsabs=1e-13, epsrel=1e-12, limit=400)
    return float(disc * value)


def barrier_price(
    kind: str,
    option_type: str,
    spot: float,
    strike: float,
    barrier: float,
    expiry: float,
    market: Market,
) -> float:
    """Reference price for any single barrier kind, rebate-free."""
    side, is_out = parse_kind(kind)
    out_price = knock_out_price(side, option_type, spot, strike, barrier, expiry, market)
    if is_out:
        return out_price
    return bs.price(option_type, spot, strike, expiry, market) - out_price
