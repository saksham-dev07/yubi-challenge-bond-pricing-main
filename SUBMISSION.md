# Yubi Engineering Campus Challenge Submission

**Submission Header:** Problem 1 – High-Precision Bond Pricing Engine  
**Candidate Name:** Saksham Agarwal  
**Institution & Roll Identifier:** VIT Bhopal | 23BCE11216  
**GitHub Repository Link:** https://github.com/saksham-dev07/yubi-challenge-bond-pricing-main  
**Target Commit Hash:** 2ee27c8334e462e7b3bf31148eb381ef3508dacc  

---

## 1. Problem Definition
Pricing bonds accurately is mostly a conventions and precision problem. Double-precision calculators drift across long schedules, mishandle stub periods or ex-dividend windows, and diverge on distressed yields. Evaluating thousands of bonds in high-precision Python loops is also too slow for batch risk runs. For primary issuance, pricing also connects with demand elasticity to find where a book clears and what price maximizes proceeds.

## 2. Solution Approach with Use Case
User workflow:
1. Submit a `BondSpec` JSON term sheet (fixed, zero-coupon, step-up, amortizing, FRN cap/floor, callable/puttable) validated via Pydantic v2.
2. Build the holiday-adjusted schedule and interpolate or bootstrap the zero curve.
3. Price single bonds in 50-digit `Decimal` for audit figures, or compile portfolios into contiguous NumPy arrays for batch pricing and YTM solving.
4. Evaluate a bid book or parametric demand curve against target supply for elasticity, clearing yield, and proceeds-optimal price.

I kept two tiers instead of a C++/Cython extension: 50-digit `Decimal` for reference pricing and NumPy for batch matrix math gives exact parity without complicating Docker builds.

## 3. User Interface Design
FastAPI serves REST endpoints (`/docs`, `/v1/price`, `/v1/price/batch`, `/v1/risk/key-rate-dv01`, `/v1/elasticity/analyze`, `/v1/curve/bootstrap`) and an HTML/SVG workbench at `/` with 7 presets, Yield/Clean Price (%) quoting, 25 bps nudges, a plain-English summary, Convexity, KR01, Demand Clearing charts, and a cash-flow table (CSV/JSON export).

## 4. System Architecture & Technical Approach
- `conventions.py` & `schedule.py`: Implements 7 day-count rules (`ACT/ACT_ICMA` with Rule-251 quasi-coupon stubs, `ACT/ACT_ISDA`, `ACT/365F`, `ACT/360`, `30/360_US`, `30E/360`, `30E/360_ISDA`), 5 roll rules, EOM preservation, and ex-dividend shut days. Schedules emit slotted `RawCashFlow` records so batch compilation avoids Pydantic instantiation overhead.
- `pricer.py` & `decimal_math.py`: Computes discounting, analytical derivatives ($D_{\text{mac}}, D_{\text{mod}}, \text{DV01}, \text{Convexity}$), and tent-basis Key-Rate DV01 ($\text{KR01}$) under a 50-digit `ROUND_HALF_EVEN` context. YTM, YTC/YTP/YTW, and Z-spread solvers use safeguarded Newton-Raphson with bisection fallback.
- `market_data.py` & `batch_engine.py`: Implements log-linear DF, linear zero, natural cubic splines (Thomas algorithm), Nelson-Siegel, and par bootstrapping. `compile_batch` packs flows into `(N, M)` `float64` matrices and evaluates discounting in log space to prevent power overflow.
- `elasticity.py`: Links duration to demand elasticity via $E_y = -E_P \cdot y \cdot D_{\text{mod}} \cdot \frac{P_{\text{dirty}}}{P_{\text{clean}}}$, using golden-section refinement for proceeds-optimal pricing.

## 5. Invariants, Concurrency & Edge Conditions
`tests/test_invariants.py` checks these invariants across randomized out-of-sample bonds:
1. `clean_price + accrued_interest == dirty_price` (`< 1e-7`).
2. Price–YTM round-trip parity (`< 1e-8` Decimal, `< 1e-10` batch).
3. Decimal50 vs. NumPy SIMD relative dirty-price parity (`< 1e-9`).
4. Row-order permutation invariance (`< 1e-13`).
5. Yield monotonicity, convexity ($\Delta P/\Delta y < 0$, Jensen midpoint inequality), finite-difference DV01 agreement, and $\sum \text{KR01}_k = \text{DV01}_{\parallel}$.
6. Non-positive price elasticity ($E_P \le 0$) and clearing allocation conservation ($Q_{\text{alloc}} \le Q_{\text{supply}}$).

Edge tests cover leap-year spans, negative yields, >500% yields, +30,000 bps Z-spreads, when-issued settlement, ex-dividend negative accrued, weekend-rolled call dates, and 8-thread concurrency under mutated outer Decimal contexts.

## 6. Empirical Benchmarks & Performance Metrics
Windows 11 (Python 3.13.4, NumPy 2.2.6, single-process CLI, `N=10,000` mixed bonds from 8-bond `data/sample_portfolio.json`):
- Schedule compilation (10,000 bonds): `1,686.76 ms` (`2,257.06 ms` cold)
- Vectorized price + risk p50 / p95 / p99: `14.72 ms / 19.46 ms / 21.67 ms` (`679,320 bonds/sec`)
- Vectorized YTM solve (10,000 bonds): `162.98 ms` (`61,358 solves/sec`), max round-trip error `2.401e-15`
- Decimal50 vs. SIMD max relative error: `2.367e-10` (yield), `2.713e-10` (curve); KR01 sum gap `0.000e+00`
- Test suite: 28/28 tests passing in `3.04s` (`-W error::RuntimeWarning`).

## 7. Trade-Off Analysis & Scalability Limits
Dense `(N, M)` padding adds ~3x memory overhead when mixing 1-flow zero-coupons with 360-flow monthly 30Y bonds, trading RAM for contiguous NumPy cache locality. At 10× scale (100,000+ bonds), Python-loop schedule building (`~17s`) becomes the bottleneck. Remediation: memoize compiled schedules by `(term_sheet_hash, settlement_date)`, switch from dense padding to CSR segmented reductions in C++/Numba, and shard batches across worker processes.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Google Antigravity (Gemini 4 Hydrogen) for initial boilerplate, curve/UI scaffolding, and test drafting.
- **Diagnosed Flaw & Fix:** Early code discounted `ACT/ACT_ICMA` cash flows using `ACT/ACT_ISDA` day counts, causing a `100.00366` par-price drift on coupon dates. It also omitted accrued interest on off-coupon call dates when Modified-Following pushed a Saturday coupon past the call date (`YTW` fell to `0.0597` instead of `0.0730`), and returned `0` for pre-issue `ACT/ACT_ICMA` gaps (`is_front_stub=False`). Caught via par-bond and option tests; fixed by accumulating schedule-aligned fractions in `_cashflow_times_years` and handling rolled/when-issued dates.
