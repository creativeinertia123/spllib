import math

import pytest

from spllib import BarrierOption, Greeks, Market
from spllib.analytics import bs

MARKET = Market(rate=0.03, div_yield=0.01, vol=0.30)


def _vanilla_fd(option_type: str, market: Market = MARKET) -> float:
    # a barrier far below spot reproduces the European vanilla
    return BarrierOption(
        spot=100.0, strike=100.0, barrier=5.0, expiry=1.0,
        kind="down-and-out", option_type=option_type,
    ).price(market)


@pytest.mark.parametrize("option_type", ["call", "put"])
def test_far_barrier_fd_matches_black_scholes(option_type):
    expected = bs.price(option_type, 100.0, 100.0, 1.0, MARKET)
    assert _vanilla_fd(option_type) == pytest.approx(expected, rel=1e-4)


def test_put_call_parity():
    call = _vanilla_fd("call")
    put = _vanilla_fd("put")
    forward = 100.0 * math.exp(-MARKET.div_yield) - 100.0 * math.exp(-MARKET.rate)
    assert call - put == pytest.approx(forward, abs=1e-4)


@pytest.mark.parametrize("option_type", ["call", "put"])
def test_bs_greeks_match_bumped_prices(option_type):
    g = bs.greeks(option_type, 100.0, 100.0, 1.0, MARKET)
    h_s, h_v, h_r, h_t = 0.01, 1e-4, 1e-4, 1e-4

    up = bs.price(option_type, 100.0 + h_s, 100.0, 1.0, MARKET)
    dn = bs.price(option_type, 100.0 - h_s, 100.0, 1.0, MARKET)
    mid = bs.price(option_type, 100.0, 100.0, 1.0, MARKET)
    assert g.delta == pytest.approx((up - dn) / (2 * h_s), abs=1e-4)
    assert g.gamma == pytest.approx((up - 2 * mid + dn) / h_s**2, abs=1e-4)

    vega_bump = bs.price(option_type, 100.0, 100.0, 1.0, MARKET.with_vol(MARKET.vol + h_v))
    vega_base = bs.price(option_type, 100.0, 100.0, 1.0, MARKET.with_vol(MARKET.vol - h_v))
    assert g.vega == pytest.approx((vega_bump - vega_base) / (2 * h_v) * 0.01, abs=1e-6)

    rate_bump = bs.price(option_type, 100.0, 100.0, 1.0, MARKET.with_rate(MARKET.rate + h_r))
    rate_base = bs.price(option_type, 100.0, 100.0, 1.0, MARKET.with_rate(MARKET.rate - h_r))
    assert g.rho == pytest.approx((rate_bump - rate_base) / (2 * h_r) * 0.01, abs=1e-6)

    shorter = bs.price(option_type, 100.0, 100.0, 1.0 - h_t, MARKET)
    assert g.theta == pytest.approx((shorter - mid) / h_t, abs=1e-3)


def test_fd_greeks_match_bs_in_vanilla_limit():
    option = BarrierOption(
        spot=100.0, strike=100.0, barrier=5.0, expiry=1.0,
        kind="down-and-out", option_type="call",
    )
    value, greeks = option.price_and_greeks(MARKET)
    expected = bs.greeks("call", 100.0, 100.0, 1.0, MARKET)
    assert isinstance(greeks, Greeks)
    assert value == pytest.approx(bs.price("call", 100.0, 100.0, 1.0, MARKET), rel=1e-4)
    assert greeks.delta == pytest.approx(expected.delta, abs=1e-3)
    assert greeks.gamma == pytest.approx(expected.gamma, abs=1e-4)
    assert greeks.vega == pytest.approx(expected.vega, abs=1e-3)
    assert greeks.theta == pytest.approx(expected.theta, abs=5e-3)
    assert greeks.rho == pytest.approx(expected.rho, abs=1e-3)


def test_implied_vol_round_trip():
    market = MARKET
    for option_type in ("call", "put"):
        for strike in (90.0, 100.0, 110.0):
            price = bs.price(option_type, 100.0, strike, 1.0, market.with_vol(0.42))
            assert bs.implied_vol(price, option_type, 100.0, strike, 1.0, market) == pytest.approx(0.42, abs=1e-8)


def test_zero_vol_price_is_discounted_intrinsic():
    market = MARKET.with_vol(0.0)
    forward = 100.0 * math.exp(-market.div_yield) - 100.0 * math.exp(-market.rate)
    assert bs.price("call", 100.0, 100.0, 1.0, market) == pytest.approx(forward)
    assert bs.price("put", 100.0, 100.0, 1.0, market) == pytest.approx(0.0)
    with pytest.raises(ValueError):
        bs.d1_d2(100.0, 100.0, 1.0, market)
