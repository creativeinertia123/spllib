"""First-order greeks with one documented convention for the whole library."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Greeks:
    """First-order sensitivities.

    Conventions (identical for every product and engine):

    - ``delta``: dV/dS, per unit of the underlying.
    - ``gamma``: d2V/dS2, per unit squared.
    - ``vega``: dV/dsigma per one volatility *point* (1% = 0.01 of vol).
    - ``theta``: dV/dt per *year*, calendar-time decay, so a long option
      carries a negative theta.
    - ``rho``: dV/dr per one *percent* (1% = 0.01 of rate).
    """

    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float

    def as_dict(self) -> dict:
        return {
            "delta": self.delta,
            "gamma": self.gamma,
            "vega": self.vega,
            "theta": self.theta,
            "rho": self.rho,
        }


def theta_from_pde(value: float, delta: float, gamma: float, spot: float, market) -> float:
    """Theta implied by the Black-Scholes PDE.

    ``dV/dt = -(0.5 vol^2 S^2 gamma + (r - q) S delta - r V)``, which is exact
    for any solution of the PDE and therefore avoids a time bump.
    """
    return -(
        0.5 * market.vol**2 * spot**2 * gamma
        + market.carry * spot * delta
        - market.rate * value
    )
