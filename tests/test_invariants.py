"""System invariant and property-based verification tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import random

import numpy as np
import pytest

from yubi_bond_engine.batch_engine import (
    compile_batch,
    price_batch_from_curve,
    price_batch_from_yields,
    solve_batch_ytm,
)
from yubi_bond_engine.conventions import BusinessDayConvention, Compounding, DayCountConvention, Frequency
from yubi_bond_engine.elasticity import analyze_price_elasticity
from yubi_bond_engine.models import (
    BondSpec,
    CurveInterpolation,
    CurvePoint,
    DemandModelType,
    DemandSpec,
    MarketCurve,
    NelsonSiegelParams,
)
from yubi_bond_engine.pricer import price_bond


def _generate_random_bonds(seed: int = 42, count: int = 40) -> list[BondSpec]:
    rng = random.Random(seed)
    dcs = [
        DayCountConvention.ACT_ACT_ICMA,
        DayCountConvention.ACT_ACT_ISDA,
        DayCountConvention.ACT_365_FIXED,
        DayCountConvention.ACT_360,
        DayCountConvention.THIRTY_360_US,
        DayCountConvention.THIRTY_E_360,
    ]
    freqs = [Frequency.ANNUAL, Frequency.SEMI_ANNUAL, Frequency.QUARTERLY, Frequency.MONTHLY]
    bonds: list[BondSpec] = []
    for i in range(count):
        issue = date(2022, 1, 1) + timedelta(days=rng.randint(0, 700))
        mat_years = rng.randint(6, 20)
        maturity = date(issue.year + mat_years, issue.month, min(issue.day, 28))
        coupon = Decimal(str(round(rng.uniform(0.03, 0.12), 4)))
        face = Decimal(rng.choice(["100", "1000", "10000"]))
        bonds.append(
            BondSpec(
                bond_id=f"INV-{i:03d}",
                face_value=face,
                coupon_rate=coupon,
                issue_date=issue,
                maturity_date=maturity,
                frequency=rng.choice(freqs),
                day_count=rng.choice(dcs),
                business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
                ex_dividend_days=rng.choice([0, 0, 10]),
            )
        )
    return bonds


def test_invariant_clean_plus_accrued_equals_dirty_and_roundtrip():
    settle = date(2026, 7, 15)
    rng = random.Random(99)
    for bond in _generate_random_bonds(seed=7, count=30):
        y = Decimal(str(round(rng.uniform(0.02, 0.14), 5)))
        val = price_bond(bond, settle, ytm=y)
        # Invariant 1: Clean + Accrued == Dirty
        assert abs((val.clean_price + val.accrued_interest) - val.dirty_price) < Decimal("1e-7")

        # Invariant 2: Price -> YTM -> Price round-trip parity
        rt = price_bond(bond, settle, clean_price_pct=val.clean_price_pct)
        assert abs(rt.ytm - val.ytm) < Decimal("1e-8")


def test_invariant_decimal50_vs_numpy_simd_parity():
    settle = date(2026, 7, 15)
    bonds = _generate_random_bonds(seed=101, count=40)
    yields = [0.05 + 0.002 * (i % 15) for i in range(len(bonds))]

    batch = compile_batch(bonds, settle)
    vec = price_batch_from_yields(batch, yields)
    solved = solve_batch_ytm(batch, dirty_prices=vec.dirty_prices)

    for i, bond in enumerate(bonds):
        dec = price_bond(bond, settle, ytm=yields[i])
        rel_dirty = abs(float(dec.dirty_price) - float(vec.dirty_prices[i])) / float(dec.dirty_price)
        rel_clean = abs(float(dec.clean_price) - float(vec.clean_prices[i])) / max(1.0, abs(float(dec.clean_price)))
        assert rel_dirty < 1e-9
        assert rel_clean < 1e-9
        assert abs(float(solved.ytms[i]) - yields[i]) < 1e-10


def test_invariant_permutation_determinism():
    settle = date(2026, 7, 15)
    bonds = _generate_random_bonds(seed=202, count=25)
    yields = [0.065 + 0.001 * i for i in range(len(bonds))]

    batch1 = compile_batch(bonds, settle)
    res1 = price_batch_from_yields(batch1, yields)
    map1 = {bid: float(res1.dirty_prices[i]) for i, bid in enumerate(res1.bond_ids)}

    perm = list(range(len(bonds)))
    random.Random(303).shuffle(perm)
    shuffled_bonds = [bonds[idx] for idx in perm]
    shuffled_yields = [yields[idx] for idx in perm]

    batch2 = compile_batch(shuffled_bonds, settle)
    res2 = price_batch_from_yields(batch2, shuffled_yields)
    map2 = {bid: float(res2.dirty_prices[i]) for i, bid in enumerate(res2.bond_ids)}

    for bid in map1:
        assert abs(map1[bid] - map2[bid]) < 1e-13


def test_invariant_monotonicity_convexity_and_dv01_identity():
    settle = date(2026, 7, 15)
    for bond in _generate_random_bonds(seed=404, count=20):
        y1 = Decimal("0.05")
        y2 = Decimal("0.09")
        y_mid = (y1 + y2) / Decimal("2")

        v1 = price_bond(bond, settle, ytm=y1)
        v2 = price_bond(bond, settle, ytm=y2)
        vm = price_bond(bond, settle, ytm=y_mid)

        # Monotonicity: higher yield => strictly lower dirty price
        assert v1.dirty_price > vm.dirty_price > v2.dirty_price
        # Strict convexity (Jensen's inequality)
        assert vm.dirty_price < (v1.dirty_price + v2.dirty_price) / Decimal("2")
        assert vm.convexity > Decimal("0")

        # Analytical DV01 vs central finite-difference DV01
        eps = Decimal("0.0001")
        vp = price_bond(bond, settle, ytm=y_mid + eps).dirty_price
        vn = price_bond(bond, settle, ytm=y_mid - eps).dirty_price
        fd_dv01 = (vn - vp) / Decimal("2")
        assert abs(vm.dv01 - fd_dv01) / max(Decimal("1"), vm.dirty_price) < Decimal("1e-7")


def test_invariant_elasticity_sign_and_allocation_conservation():
    settle = date(2026, 7, 15)
    bond = _generate_random_bonds(seed=505, count=1)[0]
    for model_type in (DemandModelType.ISOELASTIC, DemandModelType.LINEAR, DemandModelType.LOGISTIC):
        spec = DemandSpec(
            model_type=model_type,
            reference_price=100.0,
            target_supply=350.0,
            scale=5e5,
            elasticity=-1.6,
            intercept=1200.0,
            slope=8.0,
            max_demand=900.0,
            alpha=0.0,
            beta=0.4,
        )
        res = analyze_price_elasticity(bond, settle, spec, eval_ytm=0.07)
        assert res.price_elasticity <= 0.0
        assert res.yield_elasticity >= 0.0
        assert 0.0 <= res.allocated_quantity <= spec.target_supply + 1e-6
        assert np.isfinite(res.clearing_clean_price)


def test_invariant_curve_batch_parity_and_distressed_yield_bracket():
    settle = date(2026, 7, 15)
    bonds = _generate_random_bonds(seed=606, count=15)
    batch = compile_batch(bonds, settle)

    curves = [
        MarketCurve(
            interpolation=CurveInterpolation.LOG_LINEAR_DF,
            compounding=Compounding.CONTINUOUS,
            points=[CurvePoint(tenor_years=0.5, rate=0.06), CurvePoint(tenor_years=5.0, rate=0.07), CurvePoint(tenor_years=20.0, rate=0.073)],
        ),
        MarketCurve(
            interpolation=CurveInterpolation.LINEAR_ZERO,
            compounding=Compounding.SEMI_ANNUAL,
            points=[CurvePoint(tenor_years=0.5, rate=0.06), CurvePoint(tenor_years=5.0, rate=0.07), CurvePoint(tenor_years=20.0, rate=0.073)],
        ),
        MarketCurve(
            interpolation=CurveInterpolation.CUBIC_SPLINE,
            compounding=Compounding.CONTINUOUS,
            points=[CurvePoint(tenor_years=0.5, rate=0.06), CurvePoint(tenor_years=2.0, rate=0.066), CurvePoint(tenor_years=10.0, rate=0.072), CurvePoint(tenor_years=20.0, rate=0.074)],
        ),
        MarketCurve(
            interpolation=CurveInterpolation.NELSON_SIEGEL,
            compounding=Compounding.CONTINUOUS,
            nelson_siegel=NelsonSiegelParams(beta0=0.074, beta1=-0.014, beta2=0.009, tau=2.2),
        ),
    ]
    spreads = [25.0 * (i % 5) for i in range(len(bonds))]

    for curve in curves:
        vec = price_batch_from_curve(batch, curve, z_spreads_bps=spreads)
        for i, bond in enumerate(bonds):
            dec = price_bond(bond, settle, curve=curve, z_spread_bps=spreads[i])
            rel_err = abs(float(dec.dirty_price) - float(vec.dirty_prices[i])) / float(dec.dirty_price)
            assert rel_err < 1e-9

    # Distressed high-yield (>500% YTM) bracket expansion check
    distressed_y = np.array([7.50 if i % 2 == 0 else 0.08 for i in range(len(bonds))], dtype=np.float64)
    priced = price_batch_from_yields(batch, distressed_y)
    solved = solve_batch_ytm(batch, dirty_prices=priced.dirty_prices)
    assert np.max(np.abs(solved.ytms - distressed_y)) < 1e-9


def test_invariant_multithreaded_decimal_determinism():
    settle = date(2026, 7, 15)
    bonds = _generate_random_bonds(seed=707, count=24)
    yields = [Decimal(str(0.05 + 0.002 * i)) for i in range(len(bonds))]

    seq_results = [price_bond(b, settle, ytm=y) for b, y in zip(bonds, yields)]

    def _worker(idx: int):
        # Deliberately pollute thread's default decimal prec if not isolated
        import decimal
        decimal.getcontext().prec = 6 if idx % 2 == 0 else 28
        return price_bond(bonds[idx], settle, ytm=yields[idx])

    with ThreadPoolExecutor(max_workers=8) as pool:
        par_results = list(pool.map(_worker, range(len(bonds))))

    for s, p in zip(seq_results, par_results):
        assert s.dirty_price == p.dirty_price
        assert s.clean_price == p.clean_price
        assert s.modified_duration == p.modified_duration

    # Unbracketed target price (far above safe lower bound PV) must raise ValueError
    single_batch = compile_batch([bonds[0]], settle)
    with pytest.raises(ValueError, match="Yield root not bracketed"):
        solve_batch_ytm(single_batch, dirty_prices=[1e100])


def test_invariant_sample_portfolio_cli_pipeline():
    from yubi_bond_engine.cli import run_evaluation

    sample_path = Path(__file__).resolve().parents[1] / "data" / "sample_portfolio.json"
    metrics = run_evaluation(sample_path, batch_size=200)
    assert metrics["max_decimal_simd_rel_err"] < 1e-8
    assert metrics["max_ytm_roundtrip_err"] < 1e-9
