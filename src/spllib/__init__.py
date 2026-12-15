"""spllib: binary, barrier and Asian option pricing.

Public surface for the barrier family::

    from spllib import Market, BarrierOption

    market = Market(rate=0.03, vol=0.20, div_yield=0.01)
    option = BarrierOption(spot=100, strike=100, barrier=80, expiry=1,
                           kind="down-and-out", option_type="call")
    option.price(market)
    option.greeks(market)
"""

from ._version import __version__
from .analytics import bs as black_scholes
from .engines.fd import FDSettings
from .greeks import Greeks
from .market import Market
from .products.barrier import BarrierOption

__all__ = [
    "BarrierOption",
    "FDSettings",
    "Greeks",
    "Market",
    "__version__",
    "black_scholes",
]
