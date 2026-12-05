"""Decimal bond pricer, risk metrics, YTM/YTW, and spread solvers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional, Sequence

from .conventions import Compounding, DayCountConvention, Frequency, year_fraction
from .decimal_math import (
    BASIS_POINT,
    HUNDRED,
    ONE,
    TWO,
    ZERO,
    d_exp,
    d_pow,
    high_precision,
    round_money,
    to_decimal,
)
from .market_data import YieldCurveEvaluator
from .models import BondSpec, CashFlow, MarketCurve, ValuationResult
from .schedule import RawCashFlow, generate_cash_flows, generate_raw_cash_flows


def _effective_compounding_freq(bond: BondSpec, compounding: Compounding) -> Optional[int]:
    if compounding == Compounding.PERIODIC:
        return bond.frequency.periods_per_year or 2
    return compounding.periods_per_year


def _discount_factor_and_derivs(
    y: Decimal,
    t: Decimal,
    freq: Optional[int],
) -> tuple[Decimal, Decimal, Decimal]:
    """Return (DF, dDF/dy, d2DF/dy2) in 50-digit Decimal arithmetic."""
    with high_precision():
        if t <= ZERO:
            return ONE, ZERO, ZERO
        if freq is None:
            df = d_exp(-y * t)
            d1 = -t * df
            d2 = (t * t) * df
            return df, d1, d2

        m = Decimal(freq)
        base = ONE + y / m
        if base <= ZERO:
            raise ValueError(f"Invalid yield {y} for compounding frequency {freq}: 1 + y/m <= 0")
        mt = m * t
        df = d_pow(base, -mt)
        d1 = -t * df / base
        d2 = t * (t + ONE / m) * df / (base * base)
        return df, d1, d2


def compute_accrued_interest(
    bond: BondSpec,
    settlement_date: date,
    flows: Optional[Sequence[CashFlow | RawCashFlow]] = None,
) -> Decimal:
    """Compute accrued interest (cum-dividend and ex-dividend)."""
    if bond.frequency == Frequency.ZERO:
        return ZERO

    all_flows: Sequence[CashFlow | RawCashFlow] = (
        flows if flows is not None else generate_raw_cash_flows(bond, settlement_date=settlement_date)
    )
    with high_precision():
        for cf in all_flows:
            if cf.accrual_start <= settlement_date < cf.payment_date:
                # Cap accrual at accrual_end if settlement falls inside a holiday roll.
                eff_settle = min(settlement_date, cf.accrual_end)
                span_start, span_end = (eff_settle, cf.accrual_end) if cf.is_ex_dividend else (cf.accrual_start, eff_settle)
                alpha = year_fraction(
                    span_start,
                    span_end,
                    bond.day_count,
                    frequency=bond.frequency,
                    ref_start=cf.accrual_start,
                    ref_end=cf.accrual_end,
                    maturity_date=bond.maturity_date,
                    is_front_stub=(cf.period_index == 1 and cf.is_stub),
                    preserve_eom=bond.end_of_month,
                )
                amt = cf.notional_start * cf.coupon_rate * alpha
                return -amt if cf.is_ex_dividend else amt
    return ZERO


def _cashflow_times_years(
    bond: BondSpec,
    settlement_date: date,
    all_flows: Sequence[CashFlow | RawCashFlow],
) -> dict[int, Decimal]:
    """Time-to-cashflow (years) from settlement_date keyed by period_index.

    For ACT/ACT_ICMA and 30/360 conventions, accumulates schedule-consistent period
    fractions so par bonds on coupon dates price at exact par (100.000000).
    """
    times: dict[int, Decimal] = {}
    with high_precision():
        if bond.day_count in (
            DayCountConvention.ACT_ACT_ICMA,
            DayCountConvention.THIRTY_360_US,
            DayCountConvention.THIRTY_E_360,
            DayCountConvention.THIRTY_E_360_ISDA,
        ) and bond.frequency != Frequency.ZERO:
            cum_t = ZERO
            first_seen = False
            for cf in all_flows:
                if cf.payment_date <= settlement_date:
                    continue
                if not first_seen:
                    first_seen = True
                    eff_settle = min(settlement_date, cf.accrual_end)
                    if eff_settle <= cf.accrual_start:
                        # Settlement before this period started: full period plus gap from settlement
                        gap = year_fraction(
                            settlement_date,
                            cf.accrual_start,
                            bond.day_count,
                            frequency=bond.frequency,
                            ref_start=cf.accrual_start,
                            ref_end=cf.accrual_end,
                            maturity_date=bond.maturity_date,
                            is_front_stub=True,
                            preserve_eom=bond.end_of_month,
                        )
                        cum_t += gap + cf.year_fraction
                    else:
                        rem = year_fraction(
                            eff_settle,
                            cf.accrual_end,
                            bond.day_count,
                            frequency=bond.frequency,
                            ref_start=cf.accrual_start,
                            ref_end=cf.accrual_end,
                            maturity_date=bond.maturity_date,
                            is_front_stub=(cf.period_index == 1 and cf.is_stub),
                            preserve_eom=bond.end_of_month,
                        )
                        cum_t += rem
                else:
                    cum_t += cf.year_fraction
                times[cf.period_index] = cum_t
            return times

        for cf in all_flows:
            if cf.payment_date <= settlement_date:
                continue
            times[cf.period_index] = year_fraction(
                settlement_date,
                cf.payment_date,
                bond.day_count,
                frequency=bond.frequency,
                ref_start=cf.accrual_start,
                ref_end=cf.accrual_end,
                maturity_date=bond.maturity_date,
                preserve_eom=bond.end_of_month,
            )
    return times


def _remaining_flows_with_times(
    bond: BondSpec,
    settlement_date: date,
    all_flows: Sequence[CashFlow | RawCashFlow],
    cutoff_date: Optional[date] = None,
    redemption_override_pct: Optional[Decimal] = None,
) -> list[tuple[Decimal, Decimal]]:
    """Return [(t_years, amount)] for remaining cash flows after settlement_date."""
    items: list[tuple[Decimal, Decimal]] = []
    time_map = _cashflow_times_years(bond, settlement_date, all_flows)
    with high_precision():
        matched_option_flow = False
        for cf in all_flows:
            if cf.payment_date <= settlement_date:
                continue
            if cutoff_date is not None and cf.payment_date > cutoff_date and cf.accrual_end != cutoff_date:
                break

            is_option_flow = (
                cutoff_date is not None
                and redemption_override_pct is not None
                and (cf.payment_date == cutoff_date or cf.accrual_end == cutoff_date)
            )
            if cutoff_date is not None and cf.payment_date > cutoff_date and not is_option_flow:
                break

            amt = ZERO
            if not cf.is_ex_dividend:
                amt += cf.coupon_amount

            if is_option_flow:
                assert redemption_override_pct is not None
                amt += cf.notional_start * (redemption_override_pct / HUNDRED)
                matched_option_flow = True
                items.append((time_map[cf.period_index], amt))
                break
            else:
                amt += cf.principal_amount
                items.append((time_map[cf.period_index], amt))

        if cutoff_date is not None and redemption_override_pct is not None and not matched_option_flow:
            # Handle exercise date falling strictly between scheduled coupon dates
            if cutoff_date > settlement_date:
                active_notional = bond.face_value
                for cf in all_flows:
                    if cf.accrual_start <= cutoff_date <= max(cf.payment_date, cf.accrual_end):
                        active_notional = cf.notional_start
                        break
                t_call = year_fraction(settlement_date, cutoff_date, DayCountConvention.ACT_ACT_ISDA)
                call_accrued = compute_accrued_interest(bond, cutoff_date, flows=all_flows)
                items.append((t_call, active_notional * (redemption_override_pct / HUNDRED) + call_accrued))
    return items


def _price_and_risk_from_items(
    items: list[tuple[Decimal, Decimal]],
    y: Decimal,
    freq: Optional[int],
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    """Return (dirty_price, dP/dy, d2P/dy2, macaulay_dur, modified_dur)."""
    with high_precision():
        dirty = ZERO
        d1_sum = ZERO
        d2_sum = ZERO
        weighted_t = ZERO

        for t, amt in items:
            df, d1, d2 = _discount_factor_and_derivs(y, t, freq)
            pv = amt * df
            dirty += pv
            weighted_t += t * pv
            d1_sum += amt * d1
            d2_sum += amt * d2

        if dirty == ZERO:
            return ZERO, ZERO, ZERO, ZERO, ZERO

        mac_dur = weighted_t / dirty
        if freq is None:
            mod_dur = mac_dur
        else:
            mod_dur = mac_dur / (ONE + y / Decimal(freq))
        return dirty, d1_sum, d2_sum, mac_dur, mod_dur


def solve_ytm_from_items(
    items: list[tuple[Decimal, Decimal]],
    target_dirty_price: Decimal,
    freq: Optional[int],
    initial_guess: Decimal = Decimal("0.06"),
    tol: Decimal = Decimal("1e-14"),
    max_iter: int = 80,
) -> Decimal:
    """Safeguarded Newton-Raphson + bisection solver."""
    if not items:
        raise ValueError("Cannot solve YTM without remaining cash flows")
    if target_dirty_price <= ZERO:
        raise ValueError("target_dirty_price must be strictly positive")

    with high_precision():
        lo = Decimal("-0.95") if freq is None else (Decimal(-freq) + Decimal("0.001"))
        hi = Decimal("5.00")

        def f(rate: Decimal) -> tuple[Decimal, Decimal]:
            p, dp, _, _, _ = _price_and_risk_from_items(items, rate, freq)
            return p - target_dirty_price, dp

        f_lo, _ = f(lo)
        f_hi, _ = f(hi)
        # Expand upper bracket for distressed high yields
        while f_hi > ZERO and hi < Decimal("100"):
            hi *= TWO
            f_hi, _ = f(hi)

        if f_lo * f_hi > ZERO:
            raise ValueError(f"Yield root not bracketed for target dirty price {target_dirty_price}")

        y = min(max(initial_guess, lo + Decimal("1e-6")), hi - Decimal("1e-6"))
        for _ in range(max_iter):
            val, deriv = f(y)
            if abs(val) <= tol:
                return y

            if val > ZERO:
                lo = max(lo, y)
            else:
                hi = min(hi, y)

            candidate = y - val / deriv if deriv != ZERO else (lo + hi) / TWO
            if not (lo < candidate < hi):
                candidate = (lo + hi) / TWO

            if abs(candidate - y) <= tol:
                return candidate
            y = candidate

        return (lo + hi) / TWO


def solve_z_spread(
    items: list[tuple[Decimal, Decimal]],
    target_dirty_price: Decimal,
    curve: YieldCurveEvaluator,
    tol: Decimal = Decimal("1e-13"),
) -> Decimal:
    """Solve constant continuous Z-spread (decimal) over curve zero rates."""
    with high_precision():
        lo = Decimal("-0.50")
        hi = Decimal("2.00")

        def pv_and_deriv(z: Decimal) -> tuple[Decimal, Decimal]:
            pv = ZERO
            dpv = ZERO
            for t, amt in items:
                df = curve.discount_factor_decimal(t, spread=z)
                contrib = amt * df
                pv += contrib
                dpv -= t * contrib
            return pv - target_dirty_price, dpv

        f_lo, _ = pv_and_deriv(lo)
        f_hi, _ = pv_and_deriv(hi)
        while f_hi > ZERO and hi < Decimal("50"):
            hi *= TWO
            f_hi, _ = pv_and_deriv(hi)
        while f_lo < ZERO and lo > Decimal("-5"):
            lo *= TWO
            f_lo, _ = pv_and_deriv(lo)
        if f_lo * f_hi > ZERO:
            raise ValueError(f"Z-spread root not bracketed for target dirty price {target_dirty_price}")

        z = ZERO
        for _ in range(80):
            val, deriv = pv_and_deriv(z)
            if abs(val) <= tol:
                return z
            if val > ZERO:
                lo = max(lo, z)
            else:
                hi = min(hi, z)
            cand = z - val / deriv if deriv != ZERO else (lo + hi) / TWO
            if not (lo < cand < hi):
                cand = (lo + hi) / TWO
            if abs(cand - z) <= tol:
                return cand
            z = cand
        return (lo + hi) / TWO


def price_bond(
    bond: BondSpec,
    settlement_date: date,
    ytm: Optional[Decimal | float | str] = None,
    clean_price_pct: Optional[Decimal | float | str] = None,
    dirty_price: Optional[Decimal | float | str] = None,
    curve: Optional[MarketCurve] = None,
    z_spread_bps: Decimal | float | str = ZERO,
    compounding: Compounding = Compounding.PERIODIC,
    round_output: int = 8,
) -> ValuationResult:
    """Price a bond from YTM, clean/dirty price, or a MarketCurve + Z-spread."""
    if settlement_date >= bond.maturity_date:
        raise ValueError("settlement_date must be strictly before maturity_date")

    all_flows = generate_raw_cash_flows(bond, settlement_date=settlement_date)
    items = _remaining_flows_with_times(bond, settlement_date, all_flows)
    accrued = compute_accrued_interest(bond, settlement_date, flows=all_flows)
    freq = _effective_compounding_freq(bond, compounding)
    curve_eval = YieldCurveEvaluator(curve) if curve is not None else None

    with high_precision():
        solved_z_spread_bps: Optional[Decimal] = None

        if ytm is not None:
            y_dec = to_decimal(ytm)
            dirty, d1, d2, mac_dur, mod_dur = _price_and_risk_from_items(items, y_dec, freq)
        else:
            if clean_price_pct is not None:
                dirty = (to_decimal(clean_price_pct) / HUNDRED) * bond.face_value + accrued
            elif dirty_price is not None:
                dirty = to_decimal(dirty_price)
            elif curve_eval is not None:
                z_dec = to_decimal(z_spread_bps) * BASIS_POINT
                dirty = sum((amt * curve_eval.discount_factor_decimal(t, spread=z_dec) for t, amt in items), ZERO)
                solved_z_spread_bps = to_decimal(z_spread_bps)
            else:
                raise ValueError("Provide one of: ytm, clean_price_pct, dirty_price, or curve")

            y_dec = solve_ytm_from_items(items, dirty, freq, initial_guess=bond.coupon_rate or Decimal("0.06"))
            _, d1, d2, mac_dur, mod_dur = _price_and_risk_from_items(items, y_dec, freq)

        clean = dirty - accrued
        if curve_eval is not None and solved_z_spread_bps is None:
            solved_z_spread_bps = solve_z_spread(items, dirty, curve_eval) * Decimal("10000")

        dv01 = -d1 * BASIS_POINT
        convexity = (d2 / dirty) if dirty != ZERO else ZERO
        clean_pct = (clean / bond.face_value) * HUNDRED
        dirty_pct = (dirty / bond.face_value) * HUNDRED

        def _option_yields(events: list) -> list[Decimal]:
            out = []
            for ev in events:
                opt_items = _remaining_flows_with_times(
                    bond, settlement_date, all_flows, cutoff_date=ev.exercise_date, redemption_override_pct=ev.price_pct
                )
                out.append(solve_ytm_from_items(opt_items, dirty, freq, initial_guess=y_dec))
            return out

        future_calls = [c for c in bond.call_schedule if c.exercise_date > settlement_date]
        future_puts = [p for p in bond.put_schedule if p.exercise_date > settlement_date]
        ytc = min(_option_yields(future_calls)) if future_calls else None
        ytp = max(_option_yields(future_puts)) if future_puts else None
        if ytc is not None:
            ytw = min(y_dec, ytc)
        elif ytp is not None:
            ytw = max(y_dec, ytp)
        else:
            ytw = y_dec

        g_spread_bps: Optional[Decimal] = None
        if curve_eval is not None:
            mat_t = year_fraction(settlement_date, bond.maturity_date, DayCountConvention.ACT_ACT_ISDA)
            bench_r = to_decimal(curve_eval.zero_rate(float(mat_t)))
            g_spread_bps = (y_dec - bench_r) * Decimal("10000")

        return ValuationResult(
            bond_id=bond.bond_id,
            settlement_date=settlement_date,
            clean_price=round_money(clean, round_output),
            dirty_price=round_money(dirty, round_output),
            accrued_interest=round_money(accrued, round_output),
            clean_price_pct=round_money(clean_pct, round_output),
            dirty_price_pct=round_money(dirty_pct, round_output),
            ytm=round_money(y_dec, 10),
            ytc=round_money(ytc, 10) if ytc is not None else None,
            ytp=round_money(ytp, 10) if ytp is not None else None,
            ytw=round_money(ytw, 10) if ytw is not None else None,
            macaulay_duration=round_money(mac_dur, round_output),
            modified_duration=round_money(mod_dur, round_output),
            dv01=round_money(dv01, round_output),
            convexity=round_money(convexity, round_output),
            z_spread_bps=round_money(solved_z_spread_bps, 6) if solved_z_spread_bps is not None else None,
            g_spread_bps=round_money(g_spread_bps, 6) if g_spread_bps is not None else None,
            remaining_cash_flows=len(items),
        )


def _tent_weight(t: Decimal, tenors: tuple[Decimal, ...], idx: int) -> Decimal:
    """Partition-of-unity piecewise-linear tent basis weight for Key-Rate DV01."""
    k = tenors[idx]
    if len(tenors) == 1:
        return ONE
    if idx == 0:
        if t <= k:
            return ONE
        nxt = tenors[1]
        return max(ZERO, (nxt - t) / (nxt - k))
    if idx == len(tenors) - 1:
        if t >= k:
            return ONE
        prev = tenors[idx - 1]
        return max(ZERO, (t - prev) / (k - prev))
    prev = tenors[idx - 1]
    nxt = tenors[idx + 1]
    if t <= prev or t >= nxt:
        return ZERO
    if t <= k:
        return (t - prev) / (k - prev)
    return (nxt - t) / (nxt - k)


def compute_key_rate_dv01(
    bond: BondSpec,
    settlement_date: date,
    curve: MarketCurve,
    key_tenors: Sequence[float] = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0),
    z_spread_bps: Decimal | float | str = ZERO,
    shift_bps: Decimal = Decimal("1"),
    round_output: int = 8,
) -> dict[str, object]:
    """Compute Key-Rate DV01 (KR01) bucket sensitivities and parallel curve DV01 invariant."""
    if settlement_date >= bond.maturity_date:
        raise ValueError("settlement_date must be strictly before maturity_date")

    sorted_tenors = tuple(sorted(set(float(x) for x in key_tenors if x > 0.0)))
    if not sorted_tenors:
        raise ValueError("key_tenors must contain at least one positive tenor")
    dec_tenors = tuple(to_decimal(x) for x in sorted_tenors)

    all_flows = generate_raw_cash_flows(bond, settlement_date=settlement_date)
    items = _remaining_flows_with_times(bond, settlement_date, all_flows)
    curve_eval = YieldCurveEvaluator(curve)

    with high_precision():
        z_dec = to_decimal(z_spread_bps) * BASIS_POINT
        bump = to_decimal(shift_bps) * BASIS_POINT
        scale = ONE / (TWO * to_decimal(shift_bps))

        base_dfs = [curve_eval.discount_factor_decimal(t, spread=z_dec) for t, _ in items]
        base_pv = sum((amt * df for (_, amt), df in zip(items, base_dfs)), ZERO)

        # Parallel curve DV01 via central +/- shift_bps shock
        pv_up = sum((amt * df * d_exp(-bump * t) for (t, amt), df in zip(items, base_dfs)), ZERO)
        pv_dn = sum((amt * df * d_exp(bump * t) for (t, amt), df in zip(items, base_dfs)), ZERO)
        parallel_dv01 = (pv_dn - pv_up) * scale

        buckets: dict[str, Decimal] = {}
        kr_sum = ZERO
        for idx, k_float in enumerate(sorted_tenors):
            pv_k_up = ZERO
            pv_k_dn = ZERO
            for (t, amt), df in zip(items, base_dfs):
                w = _tent_weight(t, dec_tenors, idx)
                if w == ZERO:
                    pv_k_up += amt * df
                    pv_k_dn += amt * df
                else:
                    dw = bump * w * t
                    pv_k_up += amt * df * d_exp(-dw)
                    pv_k_dn += amt * df * d_exp(dw)
            kr01 = (pv_k_dn - pv_k_up) * scale
            kr_sum += kr01
            buckets[f"{k_float:g}Y"] = round_money(kr01, round_output)

        return {
            "bond_id": bond.bond_id,
            "settlement_date": settlement_date,
            "base_dirty_price": round_money(base_pv, round_output),
            "parallel_curve_dv01": round_money(parallel_dv01, round_output),
            "sum_key_rate_dv01": round_money(kr_sum, round_output),
            "key_rate_dv01s": buckets,
        }
