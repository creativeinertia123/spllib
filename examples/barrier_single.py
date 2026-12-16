"""Price all eight single-barrier kinds and compare with the analytic reference."""

from spllib import BarrierOption, Market
from spllib.analytics.barrier import barrier_price

KINDS = ("down-and-out", "up-and-out", "down-and-in", "up-and-in")
OPTION_TYPES = ("call", "put")


def main() -> None:
    market = Market(rate=0.03, div_yield=0.01, vol=0.30)
    spot, strike, expiry = 100.0, 100.0, 1.0

    print("spot=100 strike=100 expiry=1 rate=0.03 div=0.01 vol=0.30")
    print(f"{'kind':13s} {'type':4s} {'barrier':>8s} {'price':>12s} {'reference':>12s} {'abs error':>11s}")
    for kind in KINDS:
        barrier = 80.0 if kind.startswith("down") else 120.0
        for option_type in OPTION_TYPES:
            option = BarrierOption(
                spot=spot, strike=strike, barrier=barrier, expiry=expiry,
                kind=kind, option_type=option_type,
            )
            price = option.price(market)
            reference = barrier_price(kind, option_type, spot, strike, barrier, expiry, market)
            print(f"{kind:13s} {option_type:4s} {barrier:8.1f} {price:12.6f} "
                  f"{reference:12.6f} {price - reference:+11.2e}")

    option = BarrierOption(
        spot=spot, strike=strike, barrier=80.0, expiry=expiry,
        kind="down-and-out", option_type="call",
    )
    value, greeks = option.price_and_greeks(market)
    print()
    print(f"down-and-out call with greeks: value={value:.6f}")
    for name, value in greeks.as_dict().items():
        print(f"  {name:6s} {value:+.6f}")


if __name__ == "__main__":
    main()
