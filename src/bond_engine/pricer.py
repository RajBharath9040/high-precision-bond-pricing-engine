from __future__ import annotations
from datetime import date
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from .daycount import year_fraction
from .models import BondSpec, CashFlow, DayCountConvention, ValuationResult
from .schedule import generate_cash_flows


class BondPricer:
    """High-precision deterministic bond pricing and elasticity engine (28-digit Decimal core)."""

    def __init__(self, precision: int = 28) -> None:
        self.precision = precision
        self._schedule_cache: dict[BondSpec, list[CashFlow]] = {}

    def get_schedule(self, bond: BondSpec) -> list[CashFlow]:
        if bond not in self._schedule_cache:
            self._schedule_cache[bond] = generate_cash_flows(bond)
        return self._schedule_cache[bond]

    def accrued_interest(self, bond: BondSpec, settlement_date: date) -> Decimal:
        if settlement_date <= bond.issue_date or settlement_date >= bond.maturity_date or bond.frequency == 0:
            return Decimal("0")

        with localcontext() as ctx:
            ctx.prec = self.precision
            for cf in self.get_schedule(bond):
                if cf.accrual_start <= settlement_date < cf.accrual_end:
                    period_yf = year_fraction(
                        cf.accrual_start,
                        cf.accrual_end,
                        bond.day_count,
                        frequency=bond.frequency,
                        ref_start=cf.accrual_start,
                        ref_end=cf.accrual_end,
                    )
                    if period_yf == Decimal("0"):
                        return Decimal("0")
                    accrued_yf = year_fraction(
                        cf.accrual_start,
                        settlement_date,
                        bond.day_count,
                        frequency=bond.frequency,
                        ref_start=cf.accrual_start,
                        ref_end=cf.accrual_end,
                    )
                    return cf.coupon_amount * (accrued_yf / period_yf)
        return Decimal("0")

    def _periods_to_cashflow(
        self,
        bond: BondSpec,
        settlement_date: date,
        future_flows: list[CashFlow],
        idx: int,
    ) -> Decimal:
        freq = Decimal(bond.frequency if bond.frequency > 0 else 1)
        cf = future_flows[idx]
        if bond.day_count == DayCountConvention.ACT_ACT_ICMA and bond.frequency > 0:
            first_cf = future_flows[0]
            if settlement_date <= first_cf.accrual_start:
                stub_periods = Decimal("1")
            else:
                stub_yf = year_fraction(
                    settlement_date,
                    first_cf.accrual_end,
                    bond.day_count,
                    frequency=bond.frequency,
                    ref_start=first_cf.accrual_start,
                    ref_end=first_cf.accrual_end,
                )
                stub_periods = stub_yf * freq
            return stub_periods + Decimal(idx)

        t = year_fraction(
            settlement_date,
            cf.accrual_end,
            bond.day_count,
            frequency=bond.frequency if bond.frequency > 0 else 1,
            ref_start=cf.accrual_start,
            ref_end=cf.accrual_end,
        )
        return t * freq

    def dirty_price_from_ytm(self, bond: BondSpec, settlement_date: date, ytm: Decimal) -> Decimal:
        if settlement_date >= bond.maturity_date:
            return bond.face_value if settlement_date == bond.maturity_date else Decimal("0")

        freq = Decimal(bond.frequency if bond.frequency > 0 else 1)
        with localcontext() as ctx:
            ctx.prec = self.precision
            base = Decimal("1") + (ytm / freq)
            if base <= Decimal("0"):
                raise ValueError("Invalid yield causing non-positive compounding base")

            future_flows = [cf for cf in self.get_schedule(bond) if cf.accrual_end > settlement_date]
            pv = Decimal("0")
            for idx, cf in enumerate(future_flows):
                periods = self._periods_to_cashflow(bond, settlement_date, future_flows, idx)
                df = (periods * base.ln()).exp()
                pv += cf.total_amount / df
            return pv

    def solve_ytm(
        self,
        bond: BondSpec,
        settlement_date: date,
        clean_price: Decimal,
        tol: Decimal = Decimal("1e-14"),
        max_iter: int = 100,
    ) -> Decimal:
        """Safeguarded Newton-Raphson + Bisection YTM root-finder."""
        if settlement_date >= bond.maturity_date:
            return Decimal("0")

        with localcontext() as ctx:
            ctx.prec = self.precision
            ai = self.accrued_interest(bond, settlement_date)
            target_dirty = clean_price + ai

            low = Decimal("-0.50")
            high = Decimal("5.00")
            guess = bond.coupon_rate if bond.coupon_rate > Decimal("0") else Decimal("0.05")

            for _ in range(max_iter):
                f_val = self.dirty_price_from_ytm(bond, settlement_date, guess) - target_dirty
                if abs(f_val) <= tol:
                    return guess

                if f_val > Decimal("0"):
                    low = max(low, guess)
                else:
                    high = min(high, guess)

                eps = Decimal("1e-10")
                p_up = self.dirty_price_from_ytm(bond, settlement_date, guess + eps)
                p_dn = self.dirty_price_from_ytm(bond, settlement_date, guess - eps)
                deriv = (p_up - p_dn) / (Decimal("2") * eps)

                if deriv != Decimal("0"):
                    candidate = guess - (f_val / deriv)
                    if low < candidate < high:
                        guess = candidate
                        continue

                guess = (low + high) / Decimal("2")

            return guess

    def price_elasticity_of_demand(
        self,
        price_initial: Decimal,
        price_new: Decimal,
        demand_initial: Decimal,
        demand_new: Decimal,
    ) -> Decimal:
        """Midpoint (arc) Price Elasticity of Demand: (%ΔQ) / (%ΔP)."""
        if price_initial <= Decimal("0") or price_new <= Decimal("0"):
            raise ValueError("Prices must be strictly positive")
        if demand_initial < Decimal("0") or demand_new < Decimal("0"):
            raise ValueError("Demand quantities cannot be negative")

        with localcontext() as ctx:
            ctx.prec = self.precision
            avg_q = (demand_initial + demand_new) / Decimal("2")
            avg_p = (price_initial + price_new) / Decimal("2")
            if avg_q == Decimal("0") or price_new == price_initial:
                return Decimal("0")
            pct_q = (demand_new - demand_initial) / avg_q
            pct_p = (price_new - price_initial) / avg_p
            return pct_q / pct_p

    def price(
        self,
        bond: BondSpec,
        settlement_date: date,
        ytm: Decimal,
        demand_shift_pct: Decimal = Decimal("-0.015"),
        price_shock_pct: Decimal = Decimal("0.01"),
        round_places: int | None = None,
    ) -> ValuationResult:
        """Full deterministic valuation: dirty/clean price, duration, convexity, DV01, and elasticity."""

        def _fmt(val: Decimal) -> Decimal:
            if round_places is None:
                return val
            q = Decimal("10") ** (-round_places)
            return val.quantize(q, rounding=ROUND_HALF_EVEN)

        if settlement_date >= bond.maturity_date:
            redemption = bond.face_value if settlement_date == bond.maturity_date else Decimal("0")
            return ValuationResult(
                isin=bond.isin,
                settlement_date=settlement_date,
                ytm=_fmt(ytm),
                dirty_price=_fmt(redemption),
                clean_price=_fmt(redemption),
                accrued_interest=_fmt(Decimal("0")),
                macaulay_duration=_fmt(Decimal("0")),
                modified_duration=_fmt(Decimal("0")),
                convexity=_fmt(Decimal("0")),
                dv01=_fmt(Decimal("0")),
                price_elasticity_of_demand=_fmt(Decimal("0")),
                yield_elasticity_of_price=_fmt(Decimal("0")),
            )

        freq = Decimal(bond.frequency if bond.frequency > 0 else 1)

        with localcontext() as ctx:
            ctx.prec = self.precision
            base = Decimal("1") + (ytm / freq)
            ai = self.accrued_interest(bond, settlement_date)

            dirty = Decimal("0")
            weighted_t = Decimal("0")
            weighted_conv = Decimal("0")

            future_flows = [cf for cf in self.get_schedule(bond) if cf.accrual_end > settlement_date]
            for idx, cf in enumerate(future_flows):
                periods = self._periods_to_cashflow(bond, settlement_date, future_flows, idx)
                t = periods / freq
                df = (periods * base.ln()).exp()
                pv_cf = cf.total_amount / df

                dirty += pv_cf
                weighted_t += t * pv_cf
                weighted_conv += pv_cf * t * (t + (Decimal("1") / freq))

            clean = dirty - ai
            mac_dur = (weighted_t / dirty) if dirty > Decimal("0") else Decimal("0")
            mod_dur = mac_dur / base
            convexity = (weighted_conv / (dirty * base * base)) if dirty > Decimal("0") else Decimal("0")
            dv01 = dirty * mod_dur * Decimal("0.0001")
            yield_elast = -mod_dur * ytm

            shocked_price = dirty * (Decimal("1") + price_shock_pct)
            ped = self.price_elasticity_of_demand(
                price_initial=dirty if dirty > Decimal("0") else Decimal("1"),
                price_new=shocked_price if shocked_price > Decimal("0") else Decimal("1"),
                demand_initial=Decimal("100"),
                demand_new=Decimal("100") * (Decimal("1") + demand_shift_pct),
            )

            return ValuationResult(
                isin=bond.isin,
                settlement_date=settlement_date,
                ytm=_fmt(ytm),
                dirty_price=_fmt(dirty),
                clean_price=_fmt(clean),
                accrued_interest=_fmt(ai),
                macaulay_duration=_fmt(mac_dur),
                modified_duration=_fmt(mod_dur),
                convexity=_fmt(convexity),
                dv01=_fmt(dv01),
                price_elasticity_of_demand=_fmt(ped),
                yield_elasticity_of_price=_fmt(yield_elast),
            )
