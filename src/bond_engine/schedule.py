from __future__ import annotations
import calendar
from datetime import date
from decimal import Decimal
from .daycount import adjust_business_day, year_fraction
from .models import BondSpec, CashFlow


def _subtract_months(d: date, months: int, anchor_eom: bool) -> date:
    total_months = d.year * 12 + (d.month - 1) - months
    year = total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    day = last_day if anchor_eom else min(d.day, last_day)
    return date(year, month, day)


def generate_cash_flows(bond: BondSpec) -> list[CashFlow]:
    """Generates exact backward-from-maturity cash-flow schedule supporting irregular stubs."""
    if bond.frequency == 0:
        pay_date = adjust_business_day(bond.maturity_date, bond.business_day_conv, bond.holidays)
        return [
            CashFlow(
                accrual_start=bond.issue_date,
                accrual_end=bond.maturity_date,
                payment_date=pay_date,
                coupon_amount=Decimal("0"),
                principal_amount=bond.face_value,
            )
        ]

    months_step = 12 // bond.frequency
    anchor_eom = bond.maturity_date.day == calendar.monthrange(
        bond.maturity_date.year, bond.maturity_date.month
    )[1]

    unadjusted_dates: list[date] = [bond.maturity_date]
    step = 1
    while True:
        prev_dt = _subtract_months(bond.maturity_date, step * months_step, anchor_eom)
        if prev_dt <= bond.issue_date:
            unadjusted_dates.append(bond.issue_date)
            break
        unadjusted_dates.append(prev_dt)
        step += 1

    unadjusted_dates.reverse()

    flows: list[CashFlow] = []
    for idx in range(len(unadjusted_dates) - 1):
        acc_start = unadjusted_dates[idx]
        acc_end = unadjusted_dates[idx + 1]
        ref_start = _subtract_months(acc_end, months_step, anchor_eom)
        yf = year_fraction(
            acc_start,
            acc_end,
            bond.day_count,
            frequency=bond.frequency,
            ref_start=ref_start,
            ref_end=acc_end,
        )
        coupon = bond.face_value * bond.coupon_rate * yf
        principal = bond.face_value if idx == len(unadjusted_dates) - 2 else Decimal("0")
        pay_date = adjust_business_day(acc_end, bond.business_day_conv, bond.holidays)
        flows.append(
            CashFlow(
                accrual_start=acc_start,
                accrual_end=acc_end,
                payment_date=pay_date,
                coupon_amount=coupon,
                principal_amount=principal,
            )
        )
    return flows
