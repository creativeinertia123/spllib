import math

import pytest
from scipy.integrate import quad
from scipy.stats import norm

from spllib import BarrierOption, FDSettings, Market
from spllib.analytics import bs
from spllib.analytics.barrier import barrier_price, knock_out_price, no_hit_probability

DEMO = Market(rate=0.03, div_yield=0.01, vol=0.30)
HI_RATE = Market(rate=0.20, div_yield=0.0, vol=0.30)
HI_DIV = Market(rate=0.0, div_yield=0.20, vol=0.30)

KINDS = ("down-and-out", "up-and-out", "down-and-in", "up-and-in")
OPTION_TYPES = ("call", "put")
SIDES = ("down", "up")

# reduced settings for parameter sweeps; the default settings are exercised
# by the regression table below
SWEEP = FDSettings(n_spots=400, n_times=600)


def _barriers(side: str) -> tuple[float, float]:
    return (80.0, 90.0) if side == "down" else (110.0, 120.0)


def _side(kind: str) -> str:
    return kind.split("-")[0]


# --- reference implementation self-checks ------------------------------------

@pytest.mark.parametrize(
    "market",
    [HI_RATE, HI_DIV, DEMO, Market(rate=0.05, div_yield=0.0, vol=0.80)],
)
def test_knock_out_reference_matches_image_formula(market):
    # down-and-out call, B < K: C_bs(S, K) - (B/S)^(2b/sigma^2 - 1) C_bs(B^2/S, K)
    spot, strike, barrier, expiry = 100.0, 100.0, 80.0, 2.0
    exponent = 2.0 * market.carry / market.vol**2 - 1.0
    expected = bs.price("call", spot, strike, expiry, market) - (barrier / spot) ** exponent * bs.price(
        "call", barrier * barrier / spot, strike, expiry, market
    )
    actual = knock_out_price("down", "call", spot, strike, barrier, expiry, market)
    assert actual == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("market", [HI_RATE, HI_DIV, DEMO])
@pytest.mark.parametrize("side", SIDES)
def test_survival_probability_matches_density_integral(market, side):
    spot, barrier, expiry = 100.0, (80.0 if side == "down" else 130.0), 2.0
    sigma = market.vol
    sd = sigma * math.sqrt(expiry)
    nu = market.carry - 0.5 * sigma**2
    level = math.log(barrier / spot)
    weight = math.exp(2.0 * nu * level / sigma**2)

    def density(x: float) -> float:
        free = norm.pdf(x, nu * expiry, sd)
        reflected = norm.pdf(2.0 * level - x, -nu * expiry, sd)
        return free - weight * reflected

    if side == "down":
        integral, _ = quad(density, level, level + 15.0 * sd, epsabs=1e-13, epsrel=1e-12)
    else:
        integral, _ = quad(density, level - 15.0 * sd, level, epsabs=1e-13, epsrel=1e-12)
    assert integral == pytest.approx(no_hit_probability(side, spot, barrier, expiry, market), abs=1e-10)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("option_type", OPTION_TYPES)
@pytest.mark.parametrize("market", [HI_RATE, HI_DIV, DEMO])
def test_reference_prices_respect_no_arbitrage_bounds(side, option_type, market):
    expiry = 2.0
    vanilla = bs.price(option_type, 100.0, 100.0, expiry, market)
    barriers = (70.0, 80.0, 90.0, 95.0) if side == "down" else (105.0, 110.0, 120.0, 140.0)
    for barrier in barriers:
        out = barrier_price(f"{side}-and-out", option_type, 100.0, 100.0, barrier, expiry, market)
        kn_in = barrier_price(f"{side}-and-in", option_type, 100.0, 100.0, barrier, expiry, market)
        assert out >= -1e-12
        assert kn_in >= -1e-12
        assert out <= vanilla + 1e-12
        assert kn_in <= vanilla + 1e-12
        assert out + kn_in == pytest.approx(vanilla, abs=1e-12)


# --- finite difference vs reference -----------------------------------------

@pytest.mark.parametrize("market", [DEMO, HI_RATE, HI_DIV])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("option_type", OPTION_TYPES)
def test_all_kinds_match_reference(market, kind, option_type):
    expiry = 1.0 if market is DEMO else 2.0
    for barrier in _barriers(_side(kind)):
        option = BarrierOption(
            spot=100.0, strike=100.0, barrier=barrier, expiry=expiry,
            kind=kind, option_type=option_type,
        )
        expected = barrier_price(kind, option_type, 100.0, 100.0, barrier, expiry, market)
        assert option.price(market, SWEEP) == pytest.approx(expected, abs=2e-4)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("option_type", OPTION_TYPES)
def test_barrier_close_to_spot(kind, option_type):
    barrier = 95.0 if kind.startswith("down") else 105.0
    option = BarrierOption(
        spot=100.0, strike=100.0, barrier=barrier, expiry=1.0,
        kind=kind, option_type=option_type,
    )
    expected = barrier_price(kind, option_type, 100.0, 100.0, barrier, 1.0, DEMO)
    assert option.price(DEMO) == pytest.approx(expected, abs=2e-4)


@pytest.mark.parametrize("market", [DEMO, HI_RATE])
@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("option_type", OPTION_TYPES)
def test_knock_out_plus_knock_in_equals_vanilla(market, side, option_type):
    expiry = 1.0
    vanilla = bs.price(option_type, 100.0, 100.0, expiry, market)
    for barrier in _barriers(side):
        out = BarrierOption(100.0, 100.0, barrier, expiry, f"{side}-and-out", option_type).price(market, SWEEP)
        kn_in = BarrierOption(100.0, 100.0, barrier, expiry, f"{side}-and-in", option_type).price(market, SWEEP)
        assert out + kn_in == pytest.approx(vanilla, abs=2e-4)


def test_far_barrier_tends_to_vanilla():
    expiry = 1.0
    for option_type in OPTION_TYPES:
        vanilla = bs.price(option_type, 100.0, 100.0, expiry, DEMO)
        # far down barrier
        down = BarrierOption(100.0, 100.0, 5.0, expiry, "down-and-out", option_type).price(DEMO)
        assert down == pytest.approx(vanilla, rel=5e-4)
        # far up barrier
        up = BarrierOption(100.0, 100.0, 400.0, expiry, "up-and-out", option_type).price(DEMO)
        assert up == pytest.approx(vanilla, rel=5e-4)


def test_monotone_in_barrier():
    expiry = 1.0
    down_prices = [
        BarrierOption(100.0, 100.0, b, expiry, "down-and-out", "call").price(DEMO, SWEEP)
        for b in (70.0, 80.0, 90.0)
    ]
    assert down_prices[0] > down_prices[1] > down_prices[2]

    up_prices = [
        BarrierOption(100.0, 100.0, b, expiry, "up-and-out", "call").price(DEMO, SWEEP)
        for b in (120.0, 110.0, 105.0)
    ]
    assert up_prices[0] > up_prices[1] > up_prices[2]

    down_in_prices = [
        BarrierOption(100.0, 100.0, b, expiry, "down-and-in", "call").price(DEMO, SWEEP)
        for b in (70.0, 80.0, 90.0)
    ]
    assert down_in_prices[0] < down_in_prices[1] < down_in_prices[2]

    up_in_prices = [
        BarrierOption(100.0, 100.0, b, expiry, "up-and-in", "call").price(DEMO, SWEEP)
        for b in (120.0, 110.0, 105.0)
    ]
    assert up_in_prices[0] < up_in_prices[1] < up_in_prices[2]


def test_monotone_in_rebate():
    for kind, at in (("down-and-out", "hit"), ("down-and-out", "expiry"), ("down-and-in", "expiry")):
        prices = [
            BarrierOption(100.0, 100.0, 80.0, 1.0, kind, "call", rebate=r, rebate_at=at).price(DEMO, SWEEP)
            for r in (0.0, 1.0, 5.0)
        ]
        assert prices[0] < prices[1] < prices[2]


# --- rebates -----------------------------------------------------------------

def test_rebate_paid_at_hit_matches_survival_probability():
    market = Market(rate=0.0, div_yield=0.0, vol=0.30)
    expiry, rebate = 1.0, 5.0
    for side in SIDES:
        barrier = 80.0 if side == "down" else 120.0
        for option_type in OPTION_TYPES:
            kind = f"{side}-and-out"
            base = BarrierOption(100.0, 100.0, barrier, expiry, kind, option_type).price(market)
            with_rebate = BarrierOption(
                100.0, 100.0, barrier, expiry, kind, option_type, rebate=rebate, rebate_at="hit"
            ).price(market)
            hit_probability = 1.0 - no_hit_probability(side, 100.0, barrier, expiry, market)
            assert with_rebate - base == pytest.approx(rebate * hit_probability, abs=2e-4)


def test_knock_out_rebate_at_expiry():
    expiry, rebate = 1.0, 5.0
    for side in SIDES:
        barrier = 80.0 if side == "down" else 120.0
        for option_type in OPTION_TYPES:
            kind = f"{side}-and-out"
            base = BarrierOption(100.0, 100.0, barrier, expiry, kind, option_type).price(DEMO)
            with_rebate = BarrierOption(
                100.0, 100.0, barrier, expiry, kind, option_type, rebate=rebate, rebate_at="expiry"
            ).price(DEMO)
            hit_probability = 1.0 - no_hit_probability(side, 100.0, barrier, expiry, DEMO)
            expected = rebate * math.exp(-DEMO.rate * expiry) * hit_probability
            assert with_rebate - base == pytest.approx(expected, abs=2e-4)


def test_knock_in_rebate_at_expiry():
    expiry, rebate = 1.0, 5.0
    for side in SIDES:
        barrier = 80.0 if side == "down" else 120.0
        for option_type in OPTION_TYPES:
            kind = f"{side}-and-in"
            base = BarrierOption(100.0, 100.0, barrier, expiry, kind, option_type).price(DEMO)
            with_rebate = BarrierOption(
                100.0, 100.0, barrier, expiry, kind, option_type, rebate=rebate, rebate_at="expiry"
            ).price(DEMO)
            no_hit = no_hit_probability(side, 100.0, barrier, expiry, DEMO)
            expected = rebate * math.exp(-DEMO.rate * expiry) * no_hit
            assert with_rebate - base == pytest.approx(expected, abs=2e-4)


# --- convergence --------------------------------------------------------------

def test_spot_refinement_converges():
    option = BarrierOption(100.0, 100.0, 80.0, 1.0, "down-and-in", "call")
    expected = barrier_price("down-and-in", "call", 100.0, 100.0, 80.0, 1.0, DEMO)
    errors = []
    for n_spots in (200, 400, 800):
        price = option.price(DEMO, FDSettings(n_spots=n_spots, n_times=1000))
        errors.append(abs(price - expected))
    assert errors[-1] < errors[0] * 0.25
    assert errors[-1] < 1e-4


def test_time_refinement_converges():
    option = BarrierOption(100.0, 100.0, 80.0, 1.0, "down-and-out", "call")
    expected = barrier_price("down-and-out", "call", 100.0, 100.0, 80.0, 1.0, DEMO)
    errors = []
    for n_times in (125, 250, 500):
        price = option.price(DEMO, FDSettings(n_spots=800, n_times=n_times))
        errors.append(abs(price - expected))
    assert errors[-1] < errors[0] * 0.5
    assert errors[1] < errors[0]


def test_high_volatility_widens_the_domain():
    # The far boundary must stay far enough in standard deviations; without
    # the diffusion factor this market loses several percent.
    market = Market(rate=0.03, div_yield=0.01, vol=0.60)
    option = BarrierOption(100.0, 100.0, 80.0, 2.0, "down-and-out", "put")
    expected = barrier_price("down-and-out", "put", 100.0, 100.0, 80.0, 2.0, market)
    price = option.price(market, FDSettings(n_spots=300, n_times=400))
    assert price == pytest.approx(expected, abs=2e-4)


# --- documented reference table ----------------------------------------------

@pytest.mark.parametrize(
    "kind,option_type,barrier",
    [
        ("down-and-out", "call", 80.0),
        ("down-and-out", "put", 80.0),
        ("up-and-out", "call", 120.0),
        ("up-and-out", "put", 120.0),
        ("down-and-in", "call", 80.0),
        ("down-and-in", "put", 80.0),
        ("up-and-in", "call", 120.0),
        ("up-and-in", "put", 120.0),
    ],
)
def test_regression_table_demo_market(kind, option_type, barrier):
    # spot=strike=100, expiry=1, rate=0.03, div_yield=0.01, vol=0.30, no rebate
    expected = {
        ("down-and-out", "call"): 11.769174476,
        ("down-and-out", "put"): 0.817590582,
        ("up-and-out", "call"): 0.425965603,
        ("up-and-out", "put"): 9.237409653,
        ("down-and-in", "call"): 0.924830050,
        ("down-and-in", "put"): 9.915983925,
        ("up-and-in", "call"): 12.268038923,
        ("up-and-in", "put"): 1.496164853,
    }[(kind, option_type)]
    option = BarrierOption(100.0, 100.0, barrier, 1.0, kind, option_type)
    assert option.price(DEMO) == pytest.approx(expected, abs=1e-4)
