from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum


class DayCountConvention(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ICMA = "ACT/ACT_ICMA"
    THIRTY_360_US = "30/360_US"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"


@dataclass(frozen=True)
class CashFlow:
    accrual_start: date
    accrual_end: date
    payment_date: date
    coupon_amount: Decimal
    principal_amount: Decimal

    @property
    def total_amount(self) -> Decimal:
        return self.coupon_amount + self.principal_amount


@dataclass(frozen=True)
class BondSpec:
    isin: str
    face_value: Decimal
    coupon_rate: Decimal
    frequency: int
    issue_date: date
    maturity_date: date
    day_count: DayCountConvention = DayCountConvention.ACT_ACT_ICMA
    business_day_conv: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    holidays: frozenset[date] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.face_value <= Decimal("0"):
            raise ValueError("face_value must be positive")
        if self.coupon_rate < Decimal("0"):
            raise ValueError("coupon_rate cannot be negative")
        if self.frequency not in (0, 1, 2, 4, 12):
            raise ValueError("frequency must be one of 0, 1, 2, 4, 12")
        if self.frequency == 0 and self.coupon_rate != Decimal("0"):
            raise ValueError("Zero-coupon bond (frequency=0) must have coupon_rate=0")
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")


@dataclass(frozen=True)
class ValuationResult:
    isin: str
    settlement_date: date
    ytm: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    price_elasticity_of_demand: Decimal
    yield_elasticity_of_price: Decimal
