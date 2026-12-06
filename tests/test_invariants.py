import json
import pathlib
from datetime import date
from decimal import Decimal
import pytest
from bond_engine import BondPricer, BondSpec, DayCountConvention, BusinessDayConvention
from bond_engine.daycount import year_fraction


@pytest.fixture
def pricer() -> BondPricer:
    return BondPricer(precision=28)


@pytest.fixture
def sample_bond() -> BondSpec:
    return BondSpec(
        isin="US912828YV68",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        issue_date=date(2024, 2, 29),
        maturity_date=date(2034, 2, 28),
        day_count=DayCountConvention.ACT_ACT_ICMA,
    )


def test_invariant_clean_dirty_accrued_parity(pricer: BondPricer, sample_bond: BondSpec) -> None:
    res = pricer.price(sample_bond, date(2026, 5, 15), Decimal("0.055"))
    diff = abs(res.dirty_price - (res.clean_price + res.accrued_interest))
    assert diff < Decimal("1e-24")


def test_invariant_par_bond_pricing_on_coupon_date(pricer: BondPricer) -> None:
    bond = BondSpec(
        isin="PAR0000001",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2030, 1, 15),
        day_count=DayCountConvention.ACT_ACT_ICMA,
    )
    res = pricer.price(bond, date(2026, 1, 15), Decimal("0.08"))
    assert res.accrued_interest == Decimal("0")
    assert abs(res.dirty_price - Decimal("1000")) < Decimal("1e-24")
    assert abs(res.clean_price - Decimal("1000")) < Decimal("1e-24")


def test_invariant_ytm_round_trip_inversion(pricer: BondPricer, sample_bond: BondSpec) -> None:
    settle = date(2026, 7, 10)
    for target_ytm in [Decimal("-0.015"), Decimal("0.00"), Decimal("0.06"), Decimal("0.185")]:
        val = pricer.price(sample_bond, settle, target_ytm)
        recovered_ytm = pricer.solve_ytm(sample_bond, settle, val.clean_price)
        assert abs(recovered_ytm - target_ytm) < Decimal("1e-13")


def test_invariant_price_yield_monotonicity_and_convexity(pricer: BondPricer, sample_bond: BondSpec) -> None:
    settle = date(2026, 6, 1)
    p_low = pricer.price(sample_bond, settle, Decimal("0.04")).dirty_price
    p_mid = pricer.price(sample_bond, settle, Decimal("0.06")).dirty_price
    p_high = pricer.price(sample_bond, settle, Decimal("0.08")).dirty_price

    assert p_low > p_mid > p_high
    assert (p_low + p_high) / Decimal("2") > p_mid


def test_edge_case_day_count_conventions() -> None:
    d1, d2 = date(2024, 2, 29), date(2024, 8, 31)
    assert year_fraction(d1, d2, DayCountConvention.THIRTY_360_US) == Decimal("180") / Decimal("360")
    assert year_fraction(d1, d2, DayCountConvention.ACT_360) == Decimal("184") / Decimal("360")
    assert year_fraction(d1, d2, DayCountConvention.ACT_365F) == Decimal("184") / Decimal("365")


def test_edge_case_zero_coupon_and_maturity_boundary(pricer: BondPricer) -> None:
    zcb = BondSpec(
        isin="ZCB0000001",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0"),
        frequency=0,
        issue_date=date(2025, 1, 1),
        maturity_date=date(2028, 1, 1),
        day_count=DayCountConvention.ACT_365F,
    )
    res_mid = pricer.price(zcb, date(2026, 1, 1), Decimal("0.05"))
    assert res_mid.accrued_interest == Decimal("0")
    assert abs(res_mid.macaulay_duration - Decimal("2")) < Decimal("1e-24")

    res_mat = pricer.price(zcb, date(2028, 1, 1), Decimal("0.05"))
    assert res_mat.dirty_price == Decimal("100")


def test_edge_case_holiday_roll_modified_following(pricer: BondPricer) -> None:
    bond = BondSpec(
        isin="HOL0000001",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=1,
        issue_date=date(2025, 5, 31),
        maturity_date=date(2026, 5, 31),
        business_day_conv=BusinessDayConvention.MODIFIED_FOLLOWING,
    )
    cf = pricer.get_schedule(bond)[0]
    assert cf.payment_date == date(2026, 5, 29)


def test_price_elasticity_of_demand(pricer: BondPricer) -> None:
    ped = pricer.price_elasticity_of_demand(
        price_initial=Decimal("100"),
        price_new=Decimal("102"),
        demand_initial=Decimal("1000"),
        demand_new=Decimal("950"),
    )
    assert ped < Decimal("0")
    assert abs(ped - Decimal("-2.589743589743589743589743590")) < Decimal("1e-20")


def test_sample_portfolio_end_to_end(pricer: BondPricer) -> None:
    sample_path = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample_portfolio.json"
    records = json.loads(sample_path.read_text(encoding="utf-8"))
    assert len(records) == 3
    for rec in records:
        bond = BondSpec(
            isin=rec["isin"],
            face_value=Decimal(rec["face_value"]),
            coupon_rate=Decimal(rec["coupon_rate"]),
            frequency=int(rec["frequency"]),
            issue_date=date.fromisoformat(rec["issue_date"]),
            maturity_date=date.fromisoformat(rec["maturity_date"]),
            day_count=DayCountConvention(rec["day_count"]),
            business_day_conv=BusinessDayConvention(rec["business_day_conv"]),
        )
        settle = date.fromisoformat(rec["settlement_date"])
        ytm = Decimal(rec["ytm"])
        res = pricer.price(bond, settle, ytm)
        assert abs(pricer.solve_ytm(bond, settle, res.clean_price) - ytm) < Decimal("1e-13")
