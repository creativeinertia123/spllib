import math

import pytest

from spllib import BarrierOption, FDSettings, Market
from spllib.analytics import bs
from spllib.analytics.barrier import parse_kind

MARKET = Market(rate=0.03, div_yield=0.01, vol=0.20)


def _option(**overrides):
    params = dict(spot=100.0, strike=100.0, barrier=80.0, expiry=1.0,
                  kind="down-and-out", option_type="call", rebate=0.0, rebate_at="hit")
    params.update(overrides)
    return BarrierOption(**params)


@pytest.mark.parametrize("field", ["spot", "strike", "barrier", "expiry"])
@pytest.mark.parametrize("bad", [0.0, -1.0])
def test_non_positive_prices_raise(field, bad):
    with pytest.raises(ValueError):
        _option(**{field: bad})


@pytest.mark.parametrize("field", ["spot", "strike", "barrier", "expiry"])
@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, "100", None, True])
def test_non_finite_or_wrong_type_raises(field, bad):
    with pytest.raises((TypeError, ValueError)):
        _option(**{field: bad})


def test_negative_rebate_raises():
    with pytest.raises(ValueError):
        _option(rebate=-0.1)
    with pytest.raises(TypeError):
        _option(rebate="0.1")


def test_unknown_kind_raises():
    with pytest.raises(ValueError):
        _option(kind="sideways-and-out")
    with pytest.raises(ValueError):
        parse_kind("down-and-out-and-back")
    with pytest.raises(ValueError):
        parse_kind("down-and-sideways")


def test_unknown_option_type_raises():
    with pytest.raises(ValueError):
        _option(option_type="straddle")


def test_unknown_rebate_timing_raises():
    with pytest.raises(ValueError):
        _option(rebate_at="maturity")


def test_barrier_on_wrong_side_raises():
    with pytest.raises(ValueError):
        _option(barrier=120.0)  # down barrier above spot
    with pytest.raises(ValueError):
        _option(barrier=100.0)  # at the spot
    with pytest.raises(ValueError):
        _option(kind="up-and-out", barrier=80.0)
    with pytest.raises(ValueError):
        _option(kind="down-and-in", barrier=120.0)
    with pytest.raises(ValueError):
        _option(kind="up-and-in", barrier=100.0)


def test_knock_in_rebate_at_hit_raises():
    with pytest.raises(ValueError):
        _option(kind="down-and-in", rebate=1.0, rebate_at="hit")
    with pytest.raises(ValueError):
        _option(kind="up-and-in", barrier=120.0, rebate=1.0)
    # a knock-in with a rebate at expiry is valid
    option = _option(kind="down-and-in", rebate=1.0, rebate_at="expiry")
    assert option.rebate_at == "expiry"


def test_market_validation():
    with pytest.raises(ValueError):
        Market(rate=0.03, vol=-0.1)
    with pytest.raises(TypeError):
        Market(rate=math.nan, vol=0.2)
    with pytest.raises(TypeError):
        Market(rate=0.03, vol=0.2, div_yield=math.inf)
    assert Market(rate=0.03, vol=0.2).carry == pytest.approx(0.03)
    assert Market(rate=0.03, vol=0.2, div_yield=0.01).with_vol(0.3).vol == 0.3


def test_fd_settings_validation():
    with pytest.raises(ValueError):
        FDSettings(n_spots=1)
    with pytest.raises(ValueError):
        FDSettings(n_times=0)
    with pytest.raises(ValueError):
        FDSettings(domain_multiple=1.0)
    with pytest.raises(ValueError):
        FDSettings(domain_std=-0.1)
    with pytest.raises(ValueError):
        FDSettings(rannacher_steps=-2)
    with pytest.raises(ValueError):
        FDSettings(rannacher_steps=3)
    with pytest.raises(ValueError):
        FDSettings(theta=0.4)
    with pytest.raises(ValueError):
        FDSettings(theta=1.1)
    FDSettings(rannacher_steps=0)  # disabled start-up is valid
    FDSettings(theta=1.0)  # implicit Euler is valid


def test_bs_validation():
    with pytest.raises(ValueError):
        bs.price("straddle", 100.0, 100.0, 1.0, MARKET)
    with pytest.raises(ValueError):
        bs.greeks("straddle", 100.0, 100.0, 1.0, MARKET)
    with pytest.raises(ValueError):
        bs.implied_vol(10.0, "straddle", 100.0, 100.0, 1.0, MARKET)


def test_reference_validation():
    from spllib.analytics.barrier import barrier_price, no_hit_probability, knock_out_price

    with pytest.raises(ValueError):
        no_hit_probability("sideways", 100.0, 80.0, 1.0, MARKET)
    with pytest.raises(ValueError):
        no_hit_probability("down", 100.0, 80.0, 1.0, MARKET.with_vol(0.0))
    with pytest.raises(ValueError):
        knock_out_price("down", "call", 100.0, 100.0, 80.0, 0.0, MARKET)
    with pytest.raises(ValueError):
        barrier_price("down-and-out", "straddle", 100.0, 100.0, 80.0, 1.0, MARKET)
