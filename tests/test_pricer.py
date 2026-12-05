"""Unit and edge-case tests for exact Decimal pricing, YTM/YTW, spreads, and bootstrapping."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from yubi_bond_engine.conventions import BusinessDayConvention, Compounding, DayCountConvention, Frequency
from yubi_bond_engine.market_data import YieldCurveEvaluator, bootstrap_zero_curve
from yubi_bond_engine.models import BondSpec, CurveInterpolation, CurvePoint, MarketCurve, NelsonSiegelParams, OptionEvent
from yubi_bond_engine.pricer import compute_accrued_interest, compute_key_rate_dv01, price_bond


def test_par_bond_on_coupon_date():
    bond = BondSpec(
        bond_id="PAR-BOND",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.075"),
        issue_date=date(2024, 1, 15),
        maturity_date=date(2030, 1, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    res = price_bond(bond, settlement_date=date(2026, 1, 15), ytm=Decimal("0.075"))
    assert res.accrued_interest == Decimal("0")
    assert abs(res.clean_price_pct - Decimal("100")) < Decimal("1e-5")
    assert abs(res.dirty_price - Decimal("100")) < Decimal("1e-5")


def test_negative_yield_and_zero_coupon():
    zcb = BondSpec(
        bond_id="ZCB-NEG",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        issue_date=date(2024, 1, 1),
        maturity_date=date(2029, 1, 1),
        frequency=Frequency.ZERO,
        day_count=DayCountConvention.ACT_365_FIXED,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    res = price_bond(zcb, settlement_date=date(2025, 1, 1), ytm=Decimal("-0.015"))
    assert res.clean_price > Decimal("1000")
    roundtrip = price_bond(zcb, settlement_date=date(2025, 1, 1), dirty_price=res.dirty_price)
    assert abs(roundtrip.ytm - Decimal("-0.015")) < Decimal("1e-8")


def test_ex_dividend_negative_accrued():
    bond = BondSpec(
        bond_id="EXDIV-GSEC",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.08"),
        issue_date=date(2024, 1, 15),
        maturity_date=date(2028, 1, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        ex_dividend_days=15,
    )
    # Settle 5 days before 2026-07-15 coupon
    res = price_bond(bond, settlement_date=date(2026, 7, 10), ytm=Decimal("0.07"))
    assert res.accrued_interest < Decimal("0")
    assert abs((res.clean_price + res.accrued_interest) - res.dirty_price) < Decimal("1e-7")


def test_callable_ytw_and_puttable_ytp():
    callable_bond = BondSpec(
        bond_id="CALLABLE",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.09"),
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
        frequency=Frequency.ANNUAL,
        day_count=DayCountConvention.ACT_365_FIXED,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        call_schedule=[OptionEvent(exercise_date=date(2028, 1, 15), price_pct=Decimal("101"))],
    )
    res = price_bond(callable_bond, settlement_date=date(2026, 1, 15), clean_price_pct=Decimal("106"))
    assert res.ytc is not None and res.ytw is not None
    assert res.ytc < res.ytm
    assert res.ytw == res.ytc

    puttable_bond = BondSpec(
        bond_id="PUTTABLE",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
        frequency=Frequency.ANNUAL,
        day_count=DayCountConvention.ACT_365_FIXED,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        put_schedule=[OptionEvent(exercise_date=date(2028, 1, 15), price_pct=Decimal("100"))],
    )
    put_res = price_bond(puttable_bond, settlement_date=date(2026, 1, 15), clean_price_pct=Decimal("92"))
    assert put_res.ytp is not None and put_res.ytw is not None
    assert put_res.ytp > put_res.ytm
    assert put_res.ytw == put_res.ytp


def test_curve_interpolation_z_spread_and_bootstrap():
    par_pts = [
        CurvePoint(tenor_years=0.5, rate=0.060),
        CurvePoint(tenor_years=1.0, rate=0.064),
        CurvePoint(tenor_years=2.0, rate=0.068),
        CurvePoint(tenor_years=5.0, rate=0.072),
    ]
    zero_curve = bootstrap_zero_curve(par_pts, frequency_per_year=2)
    ev = YieldCurveEvaluator(zero_curve)
    # 2Y par coupon bond priced off bootstrapped curve should be ~100.0
    pv_2y = sum(0.034 * ev.discount_factor(0.5 * k) for k in range(1, 5)) + 1.0 * ev.discount_factor(2.0)
    assert abs(pv_2y - 1.0) < 1e-6

    # Nelson-Siegel + Cubic Spline curve valuation + Z-spread roundtrip
    ns_curve = MarketCurve(
        interpolation=CurveInterpolation.NELSON_SIEGEL,
        compounding=Compounding.CONTINUOUS,
        nelson_siegel=NelsonSiegelParams(beta0=0.075, beta1=-0.015, beta2=0.010, tau=2.0),
    )
    bond = BondSpec(
        bond_id="ZSPD-TEST",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.075"),
        issue_date=date(2025, 1, 15),
        maturity_date=date(2030, 1, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ISDA,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    priced = price_bond(bond, date(2026, 1, 15), curve=ns_curve, z_spread_bps=Decimal("125"))
    recheck = price_bond(bond, date(2026, 1, 15), dirty_price=priced.dirty_price, curve=ns_curve)
    assert recheck.z_spread_bps is not None
    assert abs(recheck.z_spread_bps - Decimal("125")) < Decimal("1e-3")

    spline_curve = MarketCurve(
        interpolation=CurveInterpolation.CUBIC_SPLINE,
        compounding=Compounding.CONTINUOUS,
        points=par_pts,
    )
    s_eval = YieldCurveEvaluator(spline_curve)
    assert abs(s_eval.zero_rate(1.0) - 0.064) < 1e-12
    assert compute_accrued_interest(bond, date(2026, 1, 15)) == Decimal("0")


def test_key_rate_dv01_partition_of_unity_and_rolled_call_date():
    curve = MarketCurve(
        interpolation=CurveInterpolation.CUBIC_SPLINE,
        compounding=Compounding.CONTINUOUS,
        points=[
            CurvePoint(tenor_years=0.5, rate=0.062),
            CurvePoint(tenor_years=2.0, rate=0.067),
            CurvePoint(tenor_years=5.0, rate=0.071),
            CurvePoint(tenor_years=10.0, rate=0.074),
        ],
    )
    bond = BondSpec(
        bond_id="KR01-BOND",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.08"),
        issue_date=date(2024, 5, 31),
        maturity_date=date(2034, 5, 31),
        frequency=Frequency.ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ISDA,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        # 2031-05-31 is Saturday -> MODIFIED_FOLLOWING rolls coupon payment back to Friday 2031-05-30
        call_schedule=[OptionEvent(exercise_date=date(2031, 5, 31), price_pct=Decimal("100"))],
    )
    kr = compute_key_rate_dv01(bond, date(2026, 7, 15), curve)
    assert abs(kr["sum_key_rate_dv01"] - kr["parallel_curve_dv01"]) < Decimal("1e-6")

    # Ensure rolled call date (2031-05-31 -> 2031-05-30) does not double-count principal
    val = price_bond(bond, date(2026, 7, 15), clean_price_pct=Decimal("100"))
    assert val.ytc is not None
    assert abs(val.ytc - Decimal("0.08")) < Decimal("5e-4")

    # Bootstrap when first par point > 1/freq (e.g. 1.0Y semi-annual)
    boot = bootstrap_zero_curve(
        [CurvePoint(tenor_years=1.0, rate=0.06), CurvePoint(tenor_years=2.0, rate=0.065)],
        frequency_per_year=2,
    )
    bev = YieldCurveEvaluator(boot)
    pv_1y = sum(0.03 * bev.discount_factor(0.5 * k) for k in range(1, 3)) + bev.discount_factor(1.0)
    assert abs(pv_1y - 1.0) < 1e-6


def test_when_issued_settlement_and_schema_boundaries():
    wi_bond = BondSpec(
        bond_id="WHEN-ISSUED",
        face_value=Decimal("100"),
        coupon_rate=Decimal("0.08"),
        issue_date=date(2026, 7, 15),
        maturity_date=date(2030, 7, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    wi_res = price_bond(wi_bond, settlement_date=date(2026, 7, 1), ytm=Decimal("0.08"))
    assert wi_res.accrued_interest == Decimal("0")
    assert wi_res.dirty_price < Decimal("100")

    with pytest.raises(ValidationError):
        BondSpec(
            bond_id="BAD-CALL",
            issue_date=date(2024, 1, 15),
            maturity_date=date(2028, 1, 15),
            call_schedule=[OptionEvent(exercise_date=date(2029, 1, 15), price_pct=Decimal("100"))],
        )

    # Distressed Z-spread (+30,000 bps = +300%) bracket expansion roundtrip
    curve = MarketCurve(
        interpolation=CurveInterpolation.LOG_LINEAR_DF,
        compounding=Compounding.CONTINUOUS,
        points=[CurvePoint(tenor_years=1.0, rate=0.06), CurvePoint(tenor_years=5.0, rate=0.07)],
    )
    wide_priced = price_bond(wi_bond, settlement_date=date(2027, 1, 15), curve=curve, z_spread_bps=Decimal("30000"))
    wide_rt = price_bond(wi_bond, settlement_date=date(2027, 1, 15), dirty_price=wide_priced.dirty_price, curve=curve)
    assert wide_rt.z_spread_bps is not None
    assert abs(wide_rt.z_spread_bps - Decimal("30000")) < Decimal("1e-2")
