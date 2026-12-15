"""Single-barrier European options, continuously monitored."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..analytics.barrier import parse_kind
from ..engines import fd
from ..greeks import Greeks, theta_from_pde
from ..market import Market
from ..pde import boundary

KINDS = ("down-and-out", "up-and-out", "down-and-in", "up-and-in")
OPTION_TYPES = ("call", "put")
REBATE_TIMINGS = ("hit", "expiry")


@dataclass(frozen=True)
class BarrierOption:
    """A European single-barrier option on a constant-volatility asset.

    Parameters
    ----------
    spot, strike, barrier:
        Positive prices. A down barrier must sit below the spot, an up barrier
        above it.
    expiry:
        Time to maturity in years.
    kind:
        ``"down-and-out"``, ``"up-and-out"``, ``"down-and-in"`` or
        ``"up-and-in"``.
    option_type:
        ``"call"`` or ``"put"``.
    rebate:
        Cash amount paid when the option settles without paying off. For a
        knock-out it compensates the holder of a barrier that was hit; for a
        knock-in it is paid at expiry when the barrier was never hit.
    rebate_at:
        ``"hit"`` (paid the moment the barrier is touched, default) or
        ``"expiry"``. Only knock-out options may pay at the hit; a knock-in
        settles its rebate at expiry.

    Notes
    -----
    Barrier monitoring is continuous and the barrier is imposed on a grid node,
    which is the standard node-based approximation rather than an exact
    boundary-immersion scheme. Prices are grid-limited to roughly 1e-4
    relative at the default settings.
    """

    spot: float
    strike: float
    barrier: float
    expiry: float = 1.0
    kind: str = "down-and-out"
    option_type: str = "call"
    rebate: float = 0.0
    rebate_at: str = "hit"

    def __post_init__(self) -> None:
        for name in ("spot", "strike", "barrier", "expiry", "rebate"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise TypeError(f"{name} must be a finite number, got {value!r}")
        if self.spot <= 0.0:
            raise ValueError(f"spot must be positive, got {self.spot!r}")
        if self.strike <= 0.0:
            raise ValueError(f"strike must be positive, got {self.strike!r}")
        if self.barrier <= 0.0:
            raise ValueError(f"barrier must be positive, got {self.barrier!r}")
        if self.expiry <= 0.0:
            raise ValueError(f"expiry must be positive, got {self.expiry!r}")
        if self.rebate < 0.0:
            raise ValueError(f"rebate must be non-negative, got {self.rebate!r}")
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {self.kind!r}")
        if self.option_type not in OPTION_TYPES:
            raise ValueError(f"option_type must be one of {OPTION_TYPES}, got {self.option_type!r}")
        if self.rebate_at not in REBATE_TIMINGS:
            raise ValueError(f"rebate_at must be one of {REBATE_TIMINGS}, got {self.rebate_at!r}")

        side, is_out = parse_kind(self.kind)
        if side == "down" and self.barrier >= self.spot:
            raise ValueError(
                f"a down barrier must sit below the spot (barrier={self.barrier}, spot={self.spot})"
            )
        if side == "up" and self.barrier <= self.spot:
            raise ValueError(
                f"an up barrier must sit above the spot (barrier={self.barrier}, spot={self.spot})"
            )
        if not is_out and self.rebate > 0.0 and self.rebate_at != "expiry":
            raise ValueError("a knock-in pays its rebate at expiry, so rebate_at must be 'expiry'")

    @property
    def side(self) -> str:
        return parse_kind(self.kind)[0]

    @property
    def is_knock_out(self) -> bool:
        return parse_kind(self.kind)[1]

    def _settings(self, settings: fd.FDSettings | None) -> fd.FDSettings:
        return fd.FDSettings() if settings is None else settings

    def _problem(self, market: Market, settings: fd.FDSettings) -> boundary.Problem:
        return boundary.barrier_problem(
            spot=self.spot,
            strike=self.strike,
            barrier=self.barrier,
            expiry=self.expiry,
            kind=self.kind,
            option_type=self.option_type,
            rebate=self.rebate,
            rebate_at=self.rebate_at,
            market=market,
            domain_multiple=settings.domain_multiple,
            domain_std=settings.domain_std,
        )

    def _rebate_credit(self, market: Market, settings: fd.FDSettings) -> float:
        if self.rebate == 0.0 or (self.is_knock_out and self.rebate_at == "hit"):
            return 0.0
        problem = boundary.survival_problem(
            spot=self.spot,
            strike=self.strike,
            barrier=self.barrier,
            expiry=self.expiry,
            kind=self.kind,
            market=market,
            domain_multiple=settings.domain_multiple,
            domain_std=settings.domain_std,
        )
        pv_no_hit = fd.price(problem, market, settings)
        return boundary.rebate_credit(self.kind, self.rebate, self.rebate_at, self.expiry, market, pv_no_hit)

    def price(self, market: Market, settings: fd.FDSettings | None = None) -> float:
        """Finite-difference price at the spot."""
        resolved = self._settings(settings)
        value = fd.price(self._problem(market, resolved), market, resolved)
        return value + self._rebate_credit(market, resolved)

    def price_and_greeks(
        self, market: Market, settings: fd.FDSettings | None = None
    ) -> tuple[float, Greeks]:
        """Price and greeks from one base solve plus two bumped solves per greek."""
        resolved = self._settings(settings)
        solution = fd.solve(self._problem(market, resolved), market, resolved)
        value, delta, gamma = solution.local_derivatives()
        value += self._rebate_credit(market, resolved)

        theta = theta_from_pde(value, delta, gamma, self.spot, market)

        up = market.with_vol(market.vol + 0.01)
        down = market.with_vol(max(market.vol - 0.01, 0.0))
        vega = 0.5 * (self.price(up, resolved) - self.price(down, resolved))

        rho = self.price(market.with_rate(market.rate + 0.005), resolved) - self.price(
            market.with_rate(market.rate - 0.005), resolved
        )

        return value, Greeks(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho)

    def greeks(self, market: Market, settings: fd.FDSettings | None = None) -> Greeks:
        """First-order greeks in the library conventions (see ``Greeks``)."""
        return self.price_and_greeks(market, settings)[1]
