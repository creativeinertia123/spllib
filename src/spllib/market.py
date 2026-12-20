"""Constant-parameter market model shared by every product."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Market:
    """Flat Black-Scholes market: constant rate, dividend yield and volatility.

    Parameters
    ----------
    rate:
        Continuously compounded risk-free rate, per year.
    vol:
        Constant Black-Scholes volatility, per year (0.20 means 20%).
    div_yield:
        Continuous dividend yield, per year.
    """

    rate: float
    vol: float
    div_yield: float = 0.0

    def __post_init__(self) -> None:
        for name in ("rate", "vol", "div_yield"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise TypeError(f"{name} must be a finite float, got {value!r}")
        if self.vol < 0.0:
            raise ValueError(f"vol must be non-negative, got {self.vol!r}")

    @property
    def carry(self) -> float:
        """Cost of carry ``rate - div_yield``."""
        return self.rate - self.div_yield

    def with_vol(self, vol: float) -> "Market":
        return Market(rate=self.rate, vol=vol, div_yield=self.div_yield)
    # Config vol, r and q the same

    def with_rate(self, rate: float) -> "Market":
        return Market(rate=rate, vol=self.vol, div_yield=self.div_yield)
    # Config interest rate, vol and q the same
    # We don't consider q as in P (real) world this is tied up to company decisions
