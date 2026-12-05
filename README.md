# Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine

Bond pricing, cash-flow schedule, yield-curve, and demand-clearing engine built for Problem 1 of the Yubi Engineering Campus Challenge.

## How It Works

1. `models.py` validates bond term sheets (`BondSpec`), curves (`MarketCurve`), and demand schedules (`DemandSpec`) with Pydantic v2.
2. `conventions.py` & `schedule.py` handle 7 day-count rules, 5 business-day roll rules, EOM preservation, stubs, step-up coupons, FRN cap/floors, amortization, and ex-dividend shut periods.
3. `pricer.py` & `decimal_math.py` compute clean/dirty price, accrued interest, YTM/YTC/YTP/YTW, duration, DV01, convexity, Z/G-spreads, and Key-Rate DV01 in 50-digit `Decimal` arithmetic.
4. `market_data.py` & `batch_engine.py` run curve interpolation (log-linear DF, linear zero, natural cubic spline, Nelson-Siegel, par bootstrap) and vectorized NumPy batch pricing/root-finding across `(N, M)` cash-flow matrices.
5. `elasticity.py` computes price/yield elasticity, clearing prices, and proceeds-optimal issue prices across parametric and empirical order-book demand models.
6. `api.py`, `workbench.py`, and `cli.py` expose the FastAPI service, browser workbench UI, and CLI evaluation runner.

## Quick Start

### Option A: Docker
```bash
docker build -t yubi-bond-engine:latest . && docker run --rm yubi-bond-engine:latest
```
To run both pytest and the 10k-bond CLI benchmark inside the container:
```bash
docker run --rm yubi-bond-engine:latest sh -c "pytest && python -m yubi_bond_engine.cli --portfolio data/sample_portfolio.json --batch-size 10000"
```

### Option B: Makefile (`make run`)
```bash
make run
```

### Option C: Direct Python (Linux/macOS/Windows)
```bash
pip install -r requirements.txt
PYTHONPATH=src python -m pytest && PYTHONPATH=src python -m yubi_bond_engine.cli --portfolio data/sample_portfolio.json --batch-size 10000
```

### Workbench UI & API Server
```bash
PYTHONPATH=src python -m uvicorn yubi_bond_engine.api:app --host 0.0.0.0 --port 8000
```
Open `http://localhost:8000/` for the pricing & clearing workbench, or `http://localhost:8000/docs` for the OpenAPI docs.

## Workbench Preview

**G-Sec Pricing & Demand Clearing (`IN-GSEC 7.18% 2033`):**
![G-Sec Pricing and Clearing Workbench](assets/workbench-gsec.png)

**Monthly Puttable NCD with Active Ex-Dividend Negative Accrued (`NBFC Puttable 2028`):**
![Puttable Monthly Ex-Dividend View](assets/workbench-puttable.png)

**Floating Rate Note Forward Resets with Cap/Floor (`FRN Cap/Floor 2029`):**
![FRN Cap and Floor Cash-Flow Schedule](assets/workbench-frn.png)

## Repository Layout

- `src/yubi_bond_engine/` — Core modules (`conventions.py`, `decimal_math.py`, `models.py`, `schedule.py`, `market_data.py`, `pricer.py`, `batch_engine.py`, `elasticity.py`, `workbench.py`, `api.py`, `cli.py`)
- `tests/` — Unit, edge-case, API, and invariant tests (`test_conventions.py`, `test_schedule.py`, `test_pricer.py`, `test_elasticity.py`, `test_invariants.py`, `test_api.py`)
- `data/sample_portfolio.json` — Sample portfolio of 8 bond structures, sovereign curve, and demand scenarios
- `assets/` — Workbench UI screenshots (`workbench-gsec.png`, `workbench-puttable.png`, `workbench-frn.png`)
- `Dockerfile`, `pyproject.toml`, `requirements.txt`, `Makefile` — Pinned dependencies and container setup
- `SUBMISSION.md` — Technical write-up (<= 800 words)
