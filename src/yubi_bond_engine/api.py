"""FastAPI service and browser workbench routes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from .batch_engine import compile_batch, price_batch_from_yields, solve_batch_ytm
from .conventions import Compounding
from .elasticity import analyze_price_elasticity
from .market_data import bootstrap_zero_curve
from .models import (
    BondSpec,
    CashFlow,
    CurvePoint,
    DemandSpec,
    ElasticityResult,
    MarketCurve,
    ValuationResult,
)
from .pricer import compute_key_rate_dv01, price_bond
from .schedule import generate_cash_flows
from .workbench import WORKBENCH_HTML

app = FastAPI(
    title="Yubi Bond Pricing & Elasticity API",
    version="1.0.0",
    description="50-digit Decimal bond pricer, NumPy batch engine, and demand-clearing endpoints.",
)


class ScheduleRequest(BaseModel):
    bond: BondSpec
    settlement_date: Optional[date] = None


class PriceRequest(BaseModel):
    bond: BondSpec
    settlement_date: date
    ytm: Optional[Decimal] = None
    clean_price_pct: Optional[Decimal] = None
    dirty_price: Optional[Decimal] = None
    curve: Optional[MarketCurve] = None
    z_spread_bps: Decimal = Decimal("0")
    compounding: Compounding = Compounding.PERIODIC


class BatchItemRequest(BaseModel):
    bond: BondSpec
    ytm: Optional[float] = None
    clean_price_pct: Optional[float] = None


class BatchPriceRequest(BaseModel):
    settlement_date: date
    compounding: Compounding = Compounding.PERIODIC
    items: list[BatchItemRequest] = Field(..., min_length=1)


class BatchItemResponse(BaseModel):
    bond_id: str
    clean_price: float
    dirty_price: float
    accrued_interest: float
    ytm: float
    macaulay_duration: float
    modified_duration: float
    dv01: float
    convexity: float


class ElasticityRequest(BaseModel):
    bond: BondSpec
    settlement_date: date
    demand_spec: DemandSpec
    eval_ytm: Optional[float] = None
    eval_clean_price_pct: Optional[float] = None
    compounding: Compounding = Compounding.PERIODIC


class BootstrapRequest(BaseModel):
    par_points: list[CurvePoint] = Field(..., min_length=2)
    frequency_per_year: int = Field(default=2, ge=1, le=12)
    curve_id: str = "BOOTSTRAPPED_ZERO"


class KeyRateRequest(BaseModel):
    bond: BondSpec
    settlement_date: date
    curve: MarketCurve
    key_tenors: list[float] = Field(default_factory=lambda: [0.5, 1.0, 2.0, 5.0, 10.0, 20.0])
    z_spread_bps: Decimal = Decimal("0")


@app.get("/", response_class=HTMLResponse)
def workbench() -> str:
    return WORKBENCH_HTML


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="6" fill="#1e40af"/>'
        '<text x="16" y="22" font-family="sans-serif" font-size="18" font-weight="bold" '
        'text-anchor="middle" fill="white">Y</text></svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "yubi-bond-engine", "precision": "decimal50+float64-simd"}


@app.post("/v1/schedule", response_model=list[CashFlow])
def schedule_endpoint(req: ScheduleRequest) -> list[CashFlow]:
    try:
        return generate_cash_flows(req.bond, settlement_date=req.settlement_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/price", response_model=ValuationResult)
def price_endpoint(req: PriceRequest) -> ValuationResult:
    try:
        return price_bond(
            bond=req.bond,
            settlement_date=req.settlement_date,
            ytm=req.ytm,
            clean_price_pct=req.clean_price_pct,
            dirty_price=req.dirty_price,
            curve=req.curve,
            z_spread_bps=req.z_spread_bps,
            compounding=req.compounding,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/price/batch", response_model=list[BatchItemResponse])
def batch_price_endpoint(req: BatchPriceRequest) -> list[BatchItemResponse]:
    try:
        bonds = [item.bond for item in req.items]
        batch = compile_batch(bonds, req.settlement_date, compounding=req.compounding)
        ytms = [float(item.ytm) for item in req.items if item.ytm is not None]
        clean_pxs = [float(item.clean_price_pct) for item in req.items if item.clean_price_pct is not None]
        if len(ytms) == len(req.items):
            res = price_batch_from_yields(batch, ytms)
        elif len(clean_pxs) == len(req.items):
            res = solve_batch_ytm(batch, clean_prices_pct=clean_pxs)
        else:
            raise ValueError("All batch items must uniformly provide either ytm or clean_price_pct")

        return [
            BatchItemResponse(
                bond_id=res.bond_ids[i],
                clean_price=round(float(res.clean_prices[i]), 8),
                dirty_price=round(float(res.dirty_prices[i]), 8),
                accrued_interest=round(float(res.accrued_interests[i]), 8),
                ytm=round(float(res.ytms[i]), 10),
                macaulay_duration=round(float(res.macaulay_durations[i]), 8),
                modified_duration=round(float(res.modified_durations[i]), 8),
                dv01=round(float(res.dv01s[i]), 8),
                convexity=round(float(res.convexities[i]), 8),
            )
            for i in range(batch.size)
        ]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/elasticity/analyze", response_model=ElasticityResult)
def elasticity_endpoint(req: ElasticityRequest) -> ElasticityResult:
    try:
        return analyze_price_elasticity(
            bond=req.bond,
            settlement_date=req.settlement_date,
            demand_spec=req.demand_spec,
            eval_ytm=req.eval_ytm,
            eval_clean_price_pct=req.eval_clean_price_pct,
            compounding=req.compounding,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/curve/bootstrap", response_model=MarketCurve)
def bootstrap_endpoint(req: BootstrapRequest) -> MarketCurve:
    try:
        return bootstrap_zero_curve(
            par_points=req.par_points,
            frequency_per_year=req.frequency_per_year,
            curve_id=req.curve_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/risk/key-rate-dv01")
def key_rate_dv01_endpoint(req: KeyRateRequest) -> dict[str, object]:
    try:
        return compute_key_rate_dv01(
            bond=req.bond,
            settlement_date=req.settlement_date,
            curve=req.curve,
            key_tenors=req.key_tenors,
            z_spread_bps=req.z_spread_bps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
