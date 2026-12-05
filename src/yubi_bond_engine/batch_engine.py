"""Vectorized NumPy batch bond pricing and YTM solver."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence

import numpy as np

from .conventions import Compounding
from .decimal_math import high_precision
from .market_data import YieldCurveEvaluator
from .models import BondSpec, MarketCurve
from .pricer import (
    _cashflow_times_years,
    _effective_compounding_freq,
    compute_accrued_interest,
)
from .schedule import generate_raw_cash_flows


@dataclass(frozen=True)
class CompiledBondBatch:
    """Padded contiguous arrays for batch pricing and risk."""

    bond_ids: tuple[str, ...]
    settlement_date: date
    face_values: np.ndarray        # (N,)
    accrued: np.ndarray            # (N,)
    freqs: np.ndarray              # (N,) 0.0 => continuous, else m
    coupon_rates: np.ndarray       # (N,)
    amounts: np.ndarray            # (N, M)
    times: np.ndarray              # (N, M)
    mask: np.ndarray               # (N, M) 1.0 active, 0.0 padded
    flow_counts: np.ndarray        # (N,)

    @property
    def size(self) -> int:
        return len(self.bond_ids)


@dataclass(frozen=True)
class BatchValuationResult:
    bond_ids: tuple[str, ...]
    clean_prices: np.ndarray
    dirty_prices: np.ndarray
    accrued_interests: np.ndarray
    ytms: np.ndarray
    macaulay_durations: np.ndarray
    modified_durations: np.ndarray
    dv01s: np.ndarray
    convexities: np.ndarray


@dataclass(frozen=True)
class BatchCurveValuationResult:
    bond_ids: tuple[str, ...]
    clean_prices: np.ndarray
    dirty_prices: np.ndarray
    accrued_interests: np.ndarray
    curve_dv01s: np.ndarray


def compile_batch(
    bonds: Sequence[BondSpec],
    settlement_date: date,
    compounding: Compounding = Compounding.PERIODIC,
) -> CompiledBondBatch:
    """Compile mixed BondSpecs into padded contiguous float64 matrices."""
    n = len(bonds)
    if n == 0:
        raise ValueError("Cannot compile an empty bond batch")

    per_bond_items: list[list[tuple[float, float]]] = []
    accrued_list = np.empty(n, dtype=np.float64)
    face_list = np.empty(n, dtype=np.float64)
    freq_list = np.empty(n, dtype=np.float64)
    coupon_list = np.empty(n, dtype=np.float64)
    flow_counts = np.empty(n, dtype=np.int64)
    ids: list[str] = []

    max_m = 1
    with high_precision():
        for i, bond in enumerate(bonds):
            if settlement_date >= bond.maturity_date:
                raise ValueError(f"Bond {bond.bond_id}: settlement_date >= maturity_date")
            flows = generate_raw_cash_flows(bond, settlement_date=settlement_date)
            acc = compute_accrued_interest(bond, settlement_date, flows=flows)
            time_map = _cashflow_times_years(bond, settlement_date, flows)
            items: list[tuple[float, float]] = []
            for cf in flows:
                if cf.payment_date <= settlement_date:
                    continue
                amt = float(cf.principal_amount + (0 if cf.is_ex_dividend else cf.coupon_amount))
                t = float(time_map[cf.period_index])
                items.append((t, amt))
            per_bond_items.append(items)
            max_m = max(max_m, len(items))
            ids.append(bond.bond_id)
            accrued_list[i] = float(acc)
            face_list[i] = float(bond.face_value)
            eff_freq = _effective_compounding_freq(bond, compounding)
            freq_list[i] = 0.0 if eff_freq is None else float(eff_freq)
            coupon_list[i] = float(bond.coupon_rate)
            flow_counts[i] = len(items)

    amounts = np.zeros((n, max_m), dtype=np.float64, order="C")
    times = np.zeros((n, max_m), dtype=np.float64, order="C")
    mask = np.zeros((n, max_m), dtype=np.float64, order="C")

    for i, items in enumerate(per_bond_items):
        for j, (t, amt) in enumerate(items):
            times[i, j] = t
            amounts[i, j] = amt
            mask[i, j] = 1.0

    return CompiledBondBatch(
        bond_ids=tuple(ids),
        settlement_date=settlement_date,
        face_values=face_list,
        accrued=accrued_list,
        freqs=freq_list,
        coupon_rates=coupon_list,
        amounts=amounts,
        times=times,
        mask=mask,
        flow_counts=flow_counts,
    )


def _vectorized_pv_and_derivs(
    batch: CompiledBondBatch,
    yields: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute (dirty, dP/dy, d2P/dy2, weighted_t) vectorized over (N, M)."""
    y = yields[:, None]                  # (N, 1)
    m = batch.freqs[:, None]             # (N, 1)
    t = batch.times                      # (N, M)
    amt = batch.amounts                  # (N, M)
    mask = batch.mask                    # (N, M)

    is_cont = m == 0.0
    safe_m = np.where(is_cont, 1.0, m)
    safe_base = np.maximum(np.where(is_cont, 1.0, 1.0 + y / safe_m), 1e-12)

    # Log-space discount factor evaluation prevents float64 overflow/underflow warnings
    log_df = np.where(is_cont, -y * t, -safe_m * t * np.log(safe_base))
    df = np.exp(np.clip(log_df, -700.0, 300.0)) * mask

    d1_disc = -t * df / safe_base
    d1_cont = -t * df
    d1 = np.where(is_cont, d1_cont, d1_disc)

    d2_disc = t * (t + 1.0 / safe_m) * df / (safe_base * safe_base)
    d2_cont = (t * t) * df
    d2 = np.where(is_cont, d2_cont, d2_disc)

    pv = amt * df
    dirty = np.sum(pv, axis=1)
    dp = np.sum(amt * d1, axis=1)
    d2p = np.sum(amt * d2, axis=1)
    weighted_t = np.sum(t * pv, axis=1)
    return dirty, dp, d2p, weighted_t


def price_batch_from_yields(
    batch: CompiledBondBatch,
    yields: np.ndarray | Sequence[float],
) -> BatchValuationResult:
    """Price and compute duration/DV01/convexity for N bonds given yields."""
    y_arr = np.asarray(yields, dtype=np.float64)
    if y_arr.shape != (batch.size,):
        raise ValueError(f"Expected yields shape ({batch.size},), got {y_arr.shape}")

    dirty, dp, d2p, weighted_t = _vectorized_pv_and_derivs(batch, y_arr)
    clean = dirty - batch.accrued
    mac_dur = np.where(dirty > 0.0, weighted_t / dirty, 0.0)
    is_cont = batch.freqs == 0.0
    mod_dur = np.where(is_cont, mac_dur, mac_dur / (1.0 + y_arr / np.where(is_cont, 1.0, batch.freqs)))
    dv01 = -dp * 1e-4
    convexity = np.where(dirty > 0.0, d2p / dirty, 0.0)

    return BatchValuationResult(
        bond_ids=batch.bond_ids,
        clean_prices=clean,
        dirty_prices=dirty,
        accrued_interests=batch.accrued.copy(),
        ytms=y_arr.copy(),
        macaulay_durations=mac_dur,
        modified_durations=mod_dur,
        dv01s=dv01,
        convexities=convexity,
    )


def solve_batch_ytm(
    batch: CompiledBondBatch,
    clean_prices_pct: Optional[np.ndarray | Sequence[float]] = None,
    dirty_prices: Optional[np.ndarray | Sequence[float]] = None,
    tol: float = 1e-12,
    max_iter: int = 50,
) -> BatchValuationResult:
    """Newton-Raphson + bisection YTM solver over a compiled bond batch."""
    if clean_prices_pct is not None:
        clean_arr = (np.asarray(clean_prices_pct, dtype=np.float64) / 100.0) * batch.face_values
        target_dirty = clean_arr + batch.accrued
    elif dirty_prices is not None:
        target_dirty = np.asarray(dirty_prices, dtype=np.float64)
    else:
        raise ValueError("Provide either clean_prices_pct or dirty_prices")

    if target_dirty.shape != (batch.size,):
        raise ValueError(f"Expected prices shape ({batch.size},), got {target_dirty.shape}")
    if np.any(target_dirty <= 0.0):
        raise ValueError("All target dirty prices must be strictly positive")

    is_cont = batch.freqs == 0.0
    max_t = np.maximum(np.max(batch.times, axis=1), 1e-6)
    safe_freqs = np.where(is_cont, 1.0, batch.freqs)
    # Keep lower yield bound within safe float64 PV dynamic range (exp(100) ~ 2.7e43)
    lo_disc = -safe_freqs * (1.0 - np.exp(-100.0 / (safe_freqs * max_t)))
    lo = np.where(is_cont, np.maximum(-0.95, -100.0 / max_t), np.maximum(-safe_freqs + 1e-3, lo_disc))
    hi = np.full(batch.size, 5.0, dtype=np.float64)

    # Expand upper yield bracket for deeply distressed bonds (>500% YTM)
    for _ in range(6):
        dirty_hi, _, _, _ = _vectorized_pv_and_derivs(batch, hi)
        need_expand = (dirty_hi > target_dirty) & (hi < 100.0)
        if not np.any(need_expand):
            break
        hi = np.where(need_expand, np.minimum(hi * 2.0, 100.0), hi)

    dirty_lo, _, _, _ = _vectorized_pv_and_derivs(batch, lo)
    dirty_hi, _, _, _ = _vectorized_pv_and_derivs(batch, hi)
    if np.any((dirty_lo - target_dirty) * (dirty_hi - target_dirty) > 0.0):
        raise ValueError("Yield root not bracketed for one or more target dirty prices")

    y = np.clip(np.where(batch.coupon_rates > 0.0, batch.coupon_rates, 0.06), lo + 1e-4, hi - 1e-4)

    for _ in range(max_iter):
        dirty, dp, _, _ = _vectorized_pv_and_derivs(batch, y)
        diff = dirty - target_dirty
        converged = np.abs(diff) <= tol
        if np.all(converged):
            break

        lo = np.where((~converged) & (diff > 0.0), np.maximum(lo, y), lo)
        hi = np.where((~converged) & (diff < 0.0), np.minimum(hi, y), hi)

        newton = np.where(np.abs(dp) > 1e-18, y - diff / dp, 0.5 * (lo + hi))
        in_bracket = (newton > lo) & (newton < hi)
        next_y = np.where(in_bracket, newton, 0.5 * (lo + hi))
        y = np.where(converged, y, next_y)

    return price_batch_from_yields(batch, y)


def price_batch_from_curve(
    batch: CompiledBondBatch,
    curve: MarketCurve,
    z_spreads_bps: Optional[np.ndarray | Sequence[float]] = None,
) -> BatchCurveValuationResult:
    """Vectorized curve discounting and parallel curve DV01 across N bonds."""
    curve_eval = YieldCurveEvaluator(curve)
    if z_spreads_bps is None:
        spreads = np.zeros((batch.size, 1), dtype=np.float64)
    else:
        sp = np.asarray(z_spreads_bps, dtype=np.float64)
        if sp.shape != (batch.size,):
            raise ValueError(f"Expected z_spreads_bps shape ({batch.size},), got {sp.shape}")
        spreads = (sp * 1e-4)[:, None]

    dfs = curve_eval.discount_factors_array(batch.times, spread=spreads) * batch.mask
    pv = batch.amounts * dfs
    dirty = np.sum(pv, axis=1)
    clean = dirty - batch.accrued
    curve_dv01 = np.sum(batch.times * pv, axis=1) * 1e-4
    return BatchCurveValuationResult(
        bond_ids=batch.bond_ids,
        clean_prices=clean,
        dirty_prices=dirty,
        accrued_interests=batch.accrued.copy(),
        curve_dv01s=curve_dv01,
    )
