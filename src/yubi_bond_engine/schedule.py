"""Cash-flow schedule builder supporting stubs, EOM, step-ups, FRNs, and amortization."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from .conventions import (
    Frequency,
    HolidayCalendar,
    StubType,
    add_months,
    year_fraction,
)
from .decimal_math import BASIS_POINT, HUNDRED, ONE, ZERO, high_precision
from .models import BondSpec, CashFlow


@dataclass(frozen=True, slots=True)
class RawCashFlow:
    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    year_fraction: Decimal
    coupon_rate: Decimal
    notional_start: Decimal
    coupon_amount: Decimal
    principal_amount: Decimal
    total_amount: Decimal
    is_stub: bool
    is_ex_dividend: bool


def _build_calendar(bond: BondSpec) -> HolidayCalendar:
    return HolidayCalendar.preset(bond.calendar, extra_holidays=bond.holidays)


def _step_until(anchor: date, bound: date, months_delta: int, preserve_eom: bool) -> list[date]:
    """Step forward (months_delta > 0) or backward (< 0) from anchor strictly up to bound."""
    dates = [anchor]
    k = 1
    while True:
        nxt = add_months(anchor, k * months_delta, preserve_eom=preserve_eom)
        if (months_delta > 0 and nxt >= bound) or (months_delta < 0 and nxt <= bound):
            break
        dates.append(nxt)
        k += 1
    return dates


def _generate_unadjusted_dates(bond: BondSpec) -> list[date]:
    start = bond.dated_date or bond.issue_date
    end = bond.maturity_date

    if bond.frequency == Frequency.ZERO:
        return [start, end]

    step = bond.frequency.months_per_period

    if bond.first_coupon_date is not None and bond.penultimate_coupon_date is not None:
        dates = [start] + _step_until(bond.first_coupon_date, bond.penultimate_coupon_date, step, bond.end_of_month)
        if bond.penultimate_coupon_date > dates[-1]:
            dates.append(bond.penultimate_coupon_date)
        if end > dates[-1]:
            dates.append(end)
        return dates

    if bond.penultimate_coupon_date is not None:
        dates = [end] + _step_until(bond.penultimate_coupon_date, start, -step, bond.end_of_month)
        dates.append(start)
        dates.reverse()
        return dates

    if bond.first_coupon_date is not None:
        dates = _step_until(end, bond.first_coupon_date, -step, bond.end_of_month)
        if bond.first_coupon_date < dates[-1]:
            dates.append(bond.first_coupon_date)
        dates.append(start)
        dates.reverse()
        return dates

    if bond.stub_type in (StubType.SHORT_BACK, StubType.LONG_BACK):
        dates = _step_until(start, end, step, bond.end_of_month)
        if bond.stub_type == StubType.LONG_BACK and len(dates) >= 2:
            dates[-1] = end
        else:
            dates.append(end)
        return dates

    # Default backward from maturity (AUTO / SHORT_FRONT / LONG_FRONT)
    dates = _step_until(end, start, -step, bond.end_of_month)
    if bond.stub_type == StubType.LONG_FRONT and len(dates) >= 2 and dates[-1] > start:
        dates[-1] = start
    elif dates[-1] > start:
        dates.append(start)
    dates.reverse()
    return dates


def _effective_coupon_rate(bond: BondSpec, accrual_start: date) -> Decimal:
    if bond.floating_spec is not None:
        spec = bond.floating_spec
        base = spec.forward_rates.get(accrual_start, spec.index_rate)
        with high_precision():
            rate = spec.multiplier * base + (spec.spread_bps * BASIS_POINT)
            if spec.floor_rate is not None:
                rate = max(rate, spec.floor_rate)
            if spec.cap_rate is not None:
                rate = min(rate, spec.cap_rate)
            return rate

    if bond.coupon_schedule:
        ordered = sorted(bond.coupon_schedule, key=lambda s: s.effective_date)
        chosen = bond.coupon_rate
        for step in ordered:
            if step.effective_date <= accrual_start:
                chosen = step.annual_rate
            else:
                break
        return chosen

    return bond.coupon_rate


def generate_raw_cash_flows(
    bond: BondSpec,
    settlement_date: Optional[date] = None,
) -> list[RawCashFlow]:
    """Generate slotted cash-flow records for fast batch compilation."""
    cal = _build_calendar(bond)
    unadjusted_dates = _generate_unadjusted_dates(bond)
    step_months = bond.frequency.months_per_period

    amort_events = sorted(bond.amortization_schedule, key=lambda e: e.payment_date)
    remaining_principal_fraction = ONE
    redemption_factor = bond.redemption_pct / HUNDRED

    flows: list[RawCashFlow] = []
    num_periods = len(unadjusted_dates) - 1

    with high_precision():
        for idx in range(num_periods):
            u_start = unadjusted_dates[idx]
            u_end = unadjusted_dates[idx + 1]
            pay_date = cal.adjust(u_end, bond.business_day_convention)

            if bond.accrual_adjusted:
                a_start = u_start if idx == 0 else cal.adjust(u_start, bond.business_day_convention)
                a_end = pay_date
            else:
                a_start = u_start
                a_end = u_end

            if bond.frequency == Frequency.ZERO:
                is_stub = False
                alpha = year_fraction(
                    a_start,
                    a_end,
                    bond.day_count,
                    frequency=Frequency.ANNUAL,
                    maturity_date=bond.maturity_date,
                    preserve_eom=bond.end_of_month,
                )
                rate = ZERO
            else:
                expected_end = add_months(u_start, step_months, preserve_eom=bond.end_of_month)
                expected_start = add_months(u_end, -step_months, preserve_eom=bond.end_of_month)
                is_stub = (expected_end != u_end) and (expected_start != u_start)
                alpha = year_fraction(
                    a_start,
                    a_end,
                    bond.day_count,
                    frequency=bond.frequency,
                    ref_start=u_start,
                    ref_end=u_end,
                    maturity_date=bond.maturity_date,
                    is_front_stub=(idx == 0 and is_stub),
                    preserve_eom=bond.end_of_month,
                )
                rate = _effective_coupon_rate(bond, a_start)

            notional_start = bond.face_value * remaining_principal_fraction
            coupon_amount = notional_start * rate * alpha

            if idx == num_periods - 1:
                principal_frac_paid = remaining_principal_fraction
            else:
                principal_frac_paid = sum(
                    (
                        ev.principal_fraction
                        for ev in amort_events
                        if u_start < ev.payment_date <= u_end
                    ),
                    ZERO,
                )
                principal_frac_paid = min(principal_frac_paid, remaining_principal_fraction)

            principal_amount = bond.face_value * principal_frac_paid * redemption_factor
            remaining_principal_fraction -= principal_frac_paid

            is_ex_div = False
            if settlement_date is not None and bond.ex_dividend_days > 0:
                ex_cutoff = pay_date - timedelta(days=bond.ex_dividend_days)
                if ex_cutoff <= settlement_date < pay_date:
                    is_ex_div = True

            flows.append(
                RawCashFlow(
                    period_index=idx + 1,
                    accrual_start=a_start,
                    accrual_end=a_end,
                    payment_date=pay_date,
                    year_fraction=alpha,
                    coupon_rate=rate,
                    notional_start=notional_start,
                    coupon_amount=coupon_amount,
                    principal_amount=principal_amount,
                    total_amount=coupon_amount + principal_amount,
                    is_stub=is_stub,
                    is_ex_dividend=is_ex_div,
                )
            )

    return flows


def generate_cash_flows(
    bond: BondSpec,
    settlement_date: Optional[date] = None,
) -> list[CashFlow]:
    """Generate the cash-flow schedule for a BondSpec."""
    return [
        CashFlow.model_construct(**{slot: getattr(rf, slot) for slot in RawCashFlow.__slots__})
        for rf in generate_raw_cash_flows(bond, settlement_date=settlement_date)
    ]
