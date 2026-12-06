from __future__ import annotations
import calendar
from datetime import date, timedelta
from decimal import Decimal
from .models import BusinessDayConvention, DayCountConvention


def is_business_day(d: date, holidays: frozenset[date]) -> bool:
    return d.weekday() < 5 and d not in holidays


def adjust_business_day(
    d: date,
    convention: BusinessDayConvention,
    holidays: frozenset[date],
) -> date:
    if convention == BusinessDayConvention.UNADJUSTED or is_business_day(d, holidays):
        return d

    curr = d
    while not is_business_day(curr, holidays):
        curr += timedelta(days=1)

    if convention == BusinessDayConvention.MODIFIED_FOLLOWING and curr.month != d.month:
        curr = d
        while not is_business_day(curr, holidays):
            curr -= timedelta(days=1)
    return curr


def _is_last_day_of_month(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def year_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    frequency: int = 2,
    ref_start: date | None = None,
    ref_end: date | None = None,
) -> Decimal:
    if end <= start:
        return Decimal("0")

    actual_days = Decimal((end - start).days)

    if convention == DayCountConvention.ACT_360:
        return actual_days / Decimal("360")

    if convention == DayCountConvention.ACT_365F:
        return actual_days / Decimal("365")

    if convention == DayCountConvention.THIRTY_360_US:
        d1, m1, y1 = start.day, start.month, start.year
        d2, m2, y2 = end.day, end.month, end.year

        if m1 == 2 and _is_last_day_of_month(start):
            if m2 == 2 and _is_last_day_of_month(end):
                d2 = 30
            d1 = 30
        if d2 == 31 and d1 in (30, 31):
            d2 = 30
        if d1 == 31:
            d1 = 30

        days_360 = 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)
        return Decimal(days_360) / Decimal("360")

    if convention == DayCountConvention.ACT_ACT_ICMA:
        freq = Decimal(frequency if frequency > 0 else 1)
        p_start = ref_start or start
        p_end = ref_end or end
        period_days = Decimal((p_end - p_start).days)
        if period_days <= Decimal("0"):
            return actual_days / Decimal("365")
        return actual_days / (freq * period_days)

    raise ValueError(f"Unsupported DayCountConvention: {convention}")
