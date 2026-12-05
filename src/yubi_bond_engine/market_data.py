"""Zero/yield curve interpolation, Nelson-Siegel parametric curves, and par bootstrapping."""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Sequence

import numpy as np

from .conventions import Compounding
from .decimal_math import ONE, ZERO, d_exp, high_precision, to_decimal
from .models import CurveInterpolation, CurvePoint, MarketCurve


def _solve_natural_cubic_spline(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Compute second derivatives at knots for a natural cubic spline via Thomas algorithm."""
    n = len(x)
    if n < 3:
        return np.zeros(n, dtype=np.float64)

    h = np.diff(x)
    a = np.zeros(n, dtype=np.float64)
    b = np.ones(n, dtype=np.float64)
    c = np.zeros(n, dtype=np.float64)
    rhs = np.zeros(n, dtype=np.float64)

    for i in range(1, n - 1):
        a[i] = h[i - 1]
        b[i] = 2.0 * (h[i - 1] + h[i])
        c[i] = h[i]
        rhs[i] = 6.0 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])

    # Forward sweep
    for i in range(1, n):
        w = a[i] / b[i - 1]
        b[i] -= w * c[i - 1]
        rhs[i] -= w * rhs[i - 1]

    m = np.zeros(n, dtype=np.float64)
    m[-1] = rhs[-1] / b[-1]
    for i in range(n - 2, -1, -1):
        m[i] = (rhs[i] - c[i] * m[i + 1]) / b[i]
    return m


def _eval_cubic_spline_array(x: np.ndarray, y: np.ndarray, m: np.ndarray, t: np.ndarray) -> np.ndarray:
    t_clipped = np.clip(t, x[0], x[-1])
    idx = np.clip(np.searchsorted(x, t_clipped, side="right") - 1, 0, len(x) - 2)
    h = x[idx + 1] - x[idx]
    dx1 = x[idx + 1] - t_clipped
    dx0 = t_clipped - x[idx]
    vals = (
        (m[idx] * dx1**3) / (6.0 * h)
        + (m[idx + 1] * dx0**3) / (6.0 * h)
        + (y[idx] / h - m[idx] * h / 6.0) * dx1
        + (y[idx + 1] / h - m[idx + 1] * h / 6.0) * dx0
    )
    vals = np.where(t <= x[0], y[0], vals)
    return np.where(t >= x[-1], y[-1], vals)


def rate_to_continuous(rate: float, compounding: Compounding) -> float:
    freq = compounding.periods_per_year
    return rate if freq is None else freq * math.log1p(rate / freq)


def continuous_to_rate(cont_rate: float, compounding: Compounding) -> float:
    freq = compounding.periods_per_year
    return cont_rate if freq is None else freq * math.expm1(cont_rate / freq)


def _rates_to_continuous_array(rates: np.ndarray, compounding: Compounding) -> np.ndarray:
    freq = compounding.periods_per_year
    return rates if freq is None else freq * np.log1p(rates / freq)


class YieldCurveEvaluator:
    """Spot rate and discount factor evaluator."""

    def __init__(self, curve: MarketCurve) -> None:
        self.curve = curve
        if curve.interpolation != CurveInterpolation.NELSON_SIEGEL:
            pts = sorted(curve.points, key=lambda p: p.tenor_years)
            self.tenors = np.array([p.tenor_years for p in pts], dtype=np.float64)
            self.rates = np.array([p.rate for p in pts], dtype=np.float64)
            self.cont_rates = np.array(
                [rate_to_continuous(p.rate, curve.compounding) for p in pts],
                dtype=np.float64,
            )
            self.neg_log_dfs = self.cont_rates * self.tenors
            if curve.interpolation == CurveInterpolation.CUBIC_SPLINE:
                self._spline_m = _solve_natural_cubic_spline(self.tenors, self.rates)
            else:
                self._spline_m = None
        else:
            self.tenors = np.empty(0, dtype=np.float64)
            self.rates = np.empty(0, dtype=np.float64)
            self.cont_rates = np.empty(0, dtype=np.float64)
            self.neg_log_dfs = np.empty(0, dtype=np.float64)
            self._spline_m = None

    def zero_rate(self, t: float) -> float:
        """Return spot rate in the curve's native compounding convention at tenor t."""
        if t <= 0.0:
            if self.curve.interpolation == CurveInterpolation.NELSON_SIEGEL:
                ns = self.curve.nelson_siegel
                assert ns is not None
                return ns.beta0 + ns.beta1
            return float(self.rates[0])

        if self.curve.interpolation == CurveInterpolation.NELSON_SIEGEL:
            ns = self.curve.nelson_siegel
            assert ns is not None
            x = t / ns.tau
            factor1 = (-math.expm1(-x) / x) if x > 1e-8 else (1.0 - 0.5 * x + (x * x) / 6.0)
            factor2 = factor1 - math.exp(-x)
            return ns.beta0 + ns.beta1 * factor1 + ns.beta2 * factor2

        if self.curve.interpolation == CurveInterpolation.LINEAR_ZERO:
            return float(np.interp(t, self.tenors, self.rates))

        if self.curve.interpolation == CurveInterpolation.CUBIC_SPLINE:
            assert self._spline_m is not None
            return float(_eval_cubic_spline_array(self.tenors, self.rates, self._spline_m, np.array(t, dtype=np.float64)))

        # LOG_LINEAR_DF: interpolate -ln(DF(t)) linearly, then recover zero rate
        if t <= self.tenors[0]:
            cont_r = float(self.cont_rates[0])
        elif t >= self.tenors[-1]:
            cont_r = float(self.cont_rates[-1])
        else:
            neg_log_df = float(np.interp(t, self.tenors, self.neg_log_dfs))
            cont_r = neg_log_df / t
        return continuous_to_rate(cont_r, self.curve.compounding)

    def continuous_zero_rate(self, t: float) -> float:
        return rate_to_continuous(self.zero_rate(t), self.curve.compounding)

    def discount_factor(self, t: float, spread: float = 0.0) -> float:
        if t <= 0.0:
            return 1.0
        r_cont = self.continuous_zero_rate(t) + spread
        return math.exp(-r_cont * t)

    def continuous_zero_rates_array(self, t: np.ndarray) -> np.ndarray:
        """Vectorized continuous zero-rate lookup over NumPy tenor arrays."""
        t_arr = np.asarray(t, dtype=np.float64)
        if self.curve.interpolation == CurveInterpolation.NELSON_SIEGEL:
            ns = self.curve.nelson_siegel
            assert ns is not None
            x = np.maximum(t_arr, 0.0) / ns.tau
            small = x <= 1e-8
            safe_x = np.where(small, 1.0, x)
            factor1 = np.where(small, 1.0 - 0.5 * x + (x * x) / 6.0, -np.expm1(-safe_x) / safe_x)
            factor2 = factor1 - np.exp(-x)
            native = ns.beta0 + ns.beta1 * factor1 + ns.beta2 * factor2
            return _rates_to_continuous_array(native, self.curve.compounding)

        if self.curve.interpolation == CurveInterpolation.LINEAR_ZERO:
            native = np.interp(t_arr, self.tenors, self.rates)
            return _rates_to_continuous_array(native, self.curve.compounding)

        if self.curve.interpolation == CurveInterpolation.CUBIC_SPLINE:
            assert self._spline_m is not None
            native = _eval_cubic_spline_array(self.tenors, self.rates, self._spline_m, t_arr)
            return _rates_to_continuous_array(native, self.curve.compounding)

        # LOG_LINEAR_DF
        neg_log_df = np.interp(t_arr, self.tenors, self.neg_log_dfs)
        safe_t = np.where(t_arr > 0.0, t_arr, 1.0)
        cont_r = np.where(
            t_arr <= self.tenors[0],
            self.cont_rates[0],
            np.where(t_arr >= self.tenors[-1], self.cont_rates[-1], neg_log_df / safe_t),
        )
        return cont_r

    def discount_factors_array(self, t: np.ndarray, spread: float | np.ndarray = 0.0) -> np.ndarray:
        """Vectorized discount factor exp(-(r_cont(t) + spread) * t)."""
        t_arr = np.asarray(t, dtype=np.float64)
        r_cont = self.continuous_zero_rates_array(t_arr) + spread
        return np.where(t_arr <= 0.0, 1.0, np.exp(-r_cont * t_arr))

    def discount_factor_decimal(self, t: Decimal, spread: Decimal = ZERO) -> Decimal:
        if t <= ZERO:
            return ONE
        r_cont = to_decimal(self.continuous_zero_rate(float(t)))
        with high_precision():
            return d_exp(-(r_cont + spread) * t)


def bootstrap_zero_curve(
    par_points: Sequence[CurvePoint],
    frequency_per_year: int = 2,
    curve_id: str = "BOOTSTRAPPED_ZERO",
) -> MarketCurve:
    """Bootstrap semi-annual (or m-annual) par yields into a continuous zero-rate MarketCurve."""
    pts = sorted(par_points, key=lambda p: p.tenor_years)
    step = 1.0 / frequency_per_year
    known_tenors: list[float] = []
    known_dfs: list[float] = []
    zero_points: list[CurvePoint] = []

    def interp_df(t: float, cand_T: float | None = None, cand_df: float | None = None) -> float:
        if cand_T is not None and cand_df is not None:
            tenors = known_tenors + [cand_T]
            neg_logs = [-math.log(df) for df in known_dfs] + [-math.log(cand_df)]
        else:
            if not known_tenors:
                return 1.0
            tenors = known_tenors
            neg_logs = [-math.log(df) for df in known_dfs]

        if t <= tenors[0]:
            r0 = neg_logs[0] / tenors[0]
            return math.exp(-r0 * t)
        if t >= tenors[-1]:
            rl = neg_logs[-1] / tenors[-1]
            return math.exp(-rl * t)
        return math.exp(-float(np.interp(t, tenors, neg_logs)))

    for pt in pts:
        T = pt.tenor_years
        par_y = pt.rate
        if T <= step + 1e-9:
            df_T = 1.0 / (1.0 + par_y * T)
        elif not known_tenors:
            n_periods = max(1, int(round(T * frequency_per_year)))
            df_T = (1.0 + par_y / frequency_per_year) ** (-n_periods)
        else:
            coupon = par_y / frequency_per_year
            n_periods = max(1, int(round(T * frequency_per_year)))

            def par_price_err(df_guess: float) -> float:
                pv = (1.0 + coupon) * df_guess
                for k in range(1, n_periods):
                    tk = k * step
                    pv += coupon * interp_df(tk, cand_T=T, cand_df=df_guess)
                return pv - 1.0

            lo, hi = 1e-6, 2.0
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                if par_price_err(mid) > 0.0:
                    hi = mid
                else:
                    lo = mid
            df_T = 0.5 * (lo + hi)

        zero_cont = -math.log(df_T) / T
        known_tenors.append(T)
        known_dfs.append(df_T)
        zero_points.append(CurvePoint(tenor_years=T, rate=zero_cont))

    return MarketCurve(
        curve_id=curve_id,
        interpolation=CurveInterpolation.LOG_LINEAR_DF,
        compounding=Compounding.CONTINUOUS,
        points=zero_points,
    )
