"""HTML/SVG workbench UI for bond pricing and clearing."""

WORKBENCH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Yubi Fixed-Income Pricing &amp; Clearing Workbench</title>
  <link rel="icon" href="/favicon.ico" />
  <style>
    :root {
      color-scheme: light;
      --bg: #f3f4f6;
      --surface: #ffffff;
      --sub-surface: #f8fafc;
      --border: #dfe3ea;
      --border-soft: #eef1f5;
      --ink: #0f172a;
      --ink-secondary: #475569;
      --muted: #64748b;
      --primary: #1e40af;
      --primary-hover: #1e3a8a;
      --primary-tint: #eff6ff;
      --teal: #0f766e;
      --amber: #b45309;
      --red: #b91c1c;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
    }
    * { box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.4;
      -webkit-font-smoothing: antialiased;
    }
    .topbar { background: var(--surface); border-bottom: 1px solid var(--border); padding: 0.72rem 1.5rem; }
    .topbar-inner {
      max-width: 1400px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
    }
    .brand { display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap; }
    h1 { margin: 0; font-size: 1.05rem; font-weight: 700; color: var(--ink); letter-spacing: -0.01em; }
    .sub { margin: 0; font-size: 0.78rem; color: var(--muted); }
    .nav { display: flex; align-items: center; gap: 0.65rem; font-size: 0.78rem; }
    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      padding: 0.22rem 0.55rem;
      border: 1px solid var(--border);
      border-radius: 5px;
      background: var(--sub-surface);
      color: var(--ink-secondary);
      font-family: var(--mono);
      font-size: 0.72rem;
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--teal); display: inline-block; }
    .dot.err { background: var(--red); }
    .nav a {
      color: var(--ink-secondary);
      text-decoration: none;
      padding: 0.25rem 0.5rem;
      border-radius: 5px;
      border: 1px solid transparent;
    }
    .nav a:hover { color: var(--primary); background: var(--primary-tint); border-color: #dbeafe; }

    .shell { max-width: 1400px; margin: 1.1rem auto 2rem; padding: 0 1.5rem; }
    .layout { display: grid; grid-template-columns: 332px 1fr; gap: 1rem; align-items: start; }
    @media (max-width: 1040px) { .layout { grid-template-columns: 1fr; } }

    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .sidebar { padding: 1rem; }
    .workspace { padding: 1rem; display: flex; flex-direction: column; gap: 0.9rem; }

    .group-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin: 0.85rem 0 0.35rem;
      padding-top: 0.65rem;
      border-top: 1px solid var(--border-soft);
    }
    .group-header.first { margin-top: 0; padding-top: 0; border-top: none; }
    .group-title {
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
    }
    .link-btn {
      background: none;
      border: none;
      color: var(--primary);
      font-size: 0.72rem;
      font-weight: 600;
      cursor: pointer;
      padding: 0;
    }
    .link-btn:hover { text-decoration: underline; }

    .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0.55rem; }
    label { display: block; font-size: 0.75rem; font-weight: 500; color: var(--ink-secondary); margin-top: 0.48rem; }
    input, select {
      width: 100%;
      padding: 0.42rem 0.52rem;
      margin-top: 0.22rem;
      border-radius: 5px;
      border: 1px solid #cbd5e1;
      background: var(--surface);
      color: var(--ink);
      font-size: 0.81rem;
      font-family: inherit;
    }
    input[type="number"], input[type="date"] { font-family: var(--mono); font-size: 0.79rem; }
    select { text-overflow: ellipsis; }
    #preset { padding-right: 1.5rem; font-weight: 500; }
    input:focus, select:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 2px rgba(30, 64, 175, 0.14); }

    .seg {
      display: grid;
      grid-template-columns: 1fr 1fr;
      margin-top: 0.5rem;
      background: var(--sub-surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }
    .seg button {
      border: none;
      background: transparent;
      color: var(--muted);
      font-size: 0.73rem;
      font-weight: 600;
      padding: 0.32rem 0.4rem;
      border-radius: 4px;
      cursor: pointer;
    }
    .seg button.active { background: var(--surface); color: var(--primary); box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08); }

    .quote-row { display: grid; grid-template-columns: 1fr auto auto; gap: 0.3rem; align-items: end; }
    .nudge-btn {
      padding: 0.42rem 0.5rem;
      border: 1px solid #cbd5e1;
      border-radius: 5px;
      background: var(--sub-surface);
      color: var(--ink-secondary);
      font-family: var(--mono);
      font-size: 0.73rem;
      font-weight: 600;
      cursor: pointer;
      height: 31px;
    }
    .nudge-btn:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-tint); }

    .preset-note {
      margin-top: 0.5rem;
      padding: 0.45rem 0.6rem;
      border-radius: 5px;
      background: var(--primary-tint);
      border: 1px solid #bfdbfe;
      color: #1e3a8a;
      font-size: 0.73rem;
      line-height: 1.35;
      display: none;
    }
    .btn {
      width: 100%;
      margin-top: 0.85rem;
      background: var(--primary);
      color: #ffffff;
      border: 1px solid var(--primary);
      padding: 0.56rem 0.9rem;
      border-radius: 6px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.83rem;
    }
    .btn:hover { background: var(--primary-hover); }
    .auto-hint { margin: 0.35rem 0 0; text-align: center; font-size: 0.7rem; color: var(--muted); }

    .summary-bar {
      background: var(--sub-surface);
      border: 1px solid var(--border);
      border-left: 3px solid var(--primary);
      border-radius: 6px;
      padding: 0.55rem 0.8rem;
      font-size: 0.8rem;
      color: var(--ink-secondary);
      line-height: 1.45;
    }
    .summary-bar strong { color: var(--ink); }

    .kpis {
      display: grid;
      grid-template-columns: repeat(4, minmax(135px, 1fr));
      border: 1px solid var(--border);
      border-radius: 7px;
      overflow: hidden;
      background: var(--border);
      gap: 1px;
    }
    @media (max-width: 820px) { .kpis { grid-template-columns: repeat(2, 1fr); } }
    .kpi { background: var(--surface); padding: 0.65rem 0.8rem; }
    .kpi .k {
      font-size: 0.68rem;
      font-weight: 600;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .help {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: #e2e8f0;
      color: var(--ink-secondary);
      font-size: 0.62rem;
      font-weight: 700;
      cursor: help;
      text-transform: none;
    }
    .kpi .v { font-size: 1.08rem; font-weight: 700; color: var(--ink); margin-top: 0.16rem; font-family: var(--mono); font-variant-numeric: tabular-nums; }
    .kpi .s { font-size: 0.71rem; color: var(--ink-secondary); margin-top: 0.12rem; font-family: var(--mono); font-variant-numeric: tabular-nums; }

    .charts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.85rem; }
    @media (max-width: 1180px) { .charts { grid-template-columns: 1fr; } }
    .chart-box {
      background: var(--sub-surface);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 0.68rem 0.75rem 0.55rem;
    }
    .chart-title {
      font-size: 0.76rem;
      font-weight: 600;
      color: var(--ink);
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.4rem;
    }
    .chart-title span { color: var(--muted); font-weight: 500; font-size: 0.7rem; font-family: var(--mono); }
    .chart-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
      font-size: 0.68rem;
      color: var(--muted);
      margin: 0.2rem 0 0.38rem;
    }
    .lg-item { display: inline-flex; align-items: center; gap: 0.25rem; }
    .lg-dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; }
    .lg-sq { width: 8px; height: 8px; border-radius: 2px; display: inline-block; }
    .lg-dash { width: 10px; border-top: 2px dashed var(--red); display: inline-block; }
    svg.viz { width: 100%; height: 176px; display: block; background: var(--surface); border: 1px solid var(--border-soft); border-radius: 5px; }

    .tabs-bar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); gap: 0.5rem; }
    .tabs { display: flex; gap: 0.25rem; }
    .tab-btn {
      background: transparent;
      color: var(--muted);
      border: none;
      border-bottom: 2px solid transparent;
      padding: 0.5rem 0.75rem;
      cursor: pointer;
      font-size: 0.79rem;
      font-weight: 600;
      margin-bottom: -1px;
    }
    .tab-btn:hover { color: var(--ink); }
    .tab-btn.active { color: var(--primary); border-bottom-color: var(--primary); }
    .tab-actions { display: flex; align-items: center; gap: 0.5rem; padding-bottom: 0.25rem; }
    .tab-hint { font-size: 0.71rem; color: var(--muted); font-family: var(--mono); }
    .mini-btn {
      background: var(--sub-surface);
      border: 1px solid var(--border);
      color: var(--ink-secondary);
      border-radius: 5px;
      padding: 0.24rem 0.55rem;
      font-size: 0.71rem;
      font-weight: 600;
      cursor: pointer;
    }
    .mini-btn:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-tint); }

    .table-wrap {
      overflow: auto;
      max-height: 295px;
      border: 1px solid var(--border);
      border-radius: 6px;
      scrollbar-color: #cbd5e1 #f8fafc;
      scrollbar-width: thin;
    }
    .table-wrap::-webkit-scrollbar, pre::-webkit-scrollbar { width: 8px; height: 8px; }
    .table-wrap::-webkit-scrollbar-track, pre::-webkit-scrollbar-track { background: #f8fafc; }
    .table-wrap::-webkit-scrollbar-thumb, pre::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 4px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.78rem; font-family: var(--mono); font-variant-numeric: tabular-nums; }
    th, td { padding: 0.42rem 0.6rem; border-bottom: 1px solid var(--border-soft); text-align: right; white-space: nowrap; }
    th {
      background: var(--sub-surface);
      color: var(--ink-secondary);
      position: sticky;
      top: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 0.71rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      border-bottom: 1px solid var(--border);
    }
    tbody tr:hover { background: #f8fafc; }
    tbody tr.settled { opacity: 0.55; }
    td:first-child, th:first-child { text-align: left; }
    .pill { padding: 0.1rem 0.36rem; border-radius: 4px; font-size: 0.65rem; font-weight: 700; font-family: sans-serif; }
    .pill.stub { background: #fef3c7; color: #92400e; border: 1px solid #fde68a; }
    .pill.exdiv { background: #fee2e2; color: #991b1b; border: 1px solid #fecaca; }
    .pill.settled { background: #f1f5f9; color: #64748b; border: 1px solid #e2e8f0; }

    pre {
      background: var(--sub-surface);
      color: var(--ink);
      padding: 0.85rem;
      border-radius: 6px;
      overflow: auto;
      font-size: 0.76rem;
      font-family: var(--mono);
      border: 1px solid var(--border);
      max-height: 295px;
      margin: 0;
    }
    .err-banner {
      display: none;
      padding: 0.6rem 0.85rem;
      border-radius: 6px;
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: var(--red);
      font-size: 0.8rem;
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <h1>Yubi High-Precision Bond Pricing &amp; Elasticity Workbench</h1>
        <p class="sub">Decimal-50 Reference Pricer &middot; Float64 SIMD Batch &middot; Primary Book Clearing</p>
      </div>
      <div class="nav">
        <span class="status-pill"><span id="status-dot" class="dot"></span><span id="status-badge">Ready</span></span>
        <a href="/docs" target="_blank">OpenAPI Docs</a>
        <a href="/health" target="_blank">Health</a>
      </div>
    </div>
  </header>

  <main class="shell">
    <div class="layout">
      <aside class="panel sidebar">
        <div class="group-header first">
          <span class="group-title">Instrument</span>
          <button type="button" class="link-btn" onclick="applyPreset()">Reset preset</button>
        </div>
        <label>Bond Archetype
          <select id="preset" onchange="applyPreset()">
            <option value="GSEC">IN-GSEC 7.18% 2033 (ICMA, Ex-Div)</option>
            <option value="STEPUP">Corp Step-Up Stub 2030 (30/360_US)</option>
            <option value="AMORT">Infra Amortizing NCD 2031 (ACT/365F)</option>
            <option value="FRN">FRN Cap/Floor 2029 (ACT/360, EOM)</option>
            <option value="CALLABLE">PSU Callable 7.90% 2034 (YTW)</option>
            <option value="PUTTABLE">NBFC Puttable Monthly 2028 (30E/360)</option>
            <option value="ZERO">Zero-Coupon Strip 2032 (ACT/365F)</option>
          </select>
        </label>
        <div id="preset-note" class="preset-note"></div>
        <div class="row2">
          <label>Face Value <input id="face" type="number" step="10" min="1" value="100" oninput="scheduleUpdate()" /></label>
          <label>Coupon Rate (%) <input id="coupon_pct" type="number" step="0.01" min="0" max="100" value="7.18" oninput="scheduleUpdate()" /></label>
        </div>

        <div class="group-header"><span class="group-title">Quote &amp; Dates</span></div>
        <div class="seg" role="group" aria-label="Quote mode">
          <button id="mode-ytm" type="button" class="active" onclick="setQuoteMode('ytm')">Quote by Yield (%)</button>
          <button id="mode-px" type="button" onclick="setQuoteMode('price')">Quote by Clean Px (%)</button>
        </div>
        <div id="ytm-wrap" class="quote-row">
          <label>Yield to Maturity (%)
            <input id="ytm_pct" type="number" step="0.01" value="7.05" oninput="scheduleUpdate()" />
          </label>
          <button type="button" class="nudge-btn" title="Decrease yield by 25 bps" onclick="nudgeQuote(-0.25)">-25bp</button>
          <button type="button" class="nudge-btn" title="Increase yield by 25 bps" onclick="nudgeQuote(0.25)">+25bp</button>
        </div>
        <div id="px-wrap" class="quote-row" style="display:none;">
          <label>Clean Price (% of Par)
            <input id="clean_px_input" type="number" step="0.05" min="1" value="100.71" oninput="scheduleUpdate()" />
          </label>
          <button type="button" class="nudge-btn" title="Decrease clean price by 0.50" onclick="nudgeQuote(-0.50)">-0.50</button>
          <button type="button" class="nudge-btn" title="Increase clean price by 0.50" onclick="nudgeQuote(0.50)">+0.50</button>
        </div>

        <div class="row2">
          <label>Issue Date <input id="issue_date" type="date" value="2023-08-14" onchange="scheduleUpdate()" /></label>
          <label>Maturity Date <input id="maturity_date" type="date" value="2033-08-14" onchange="scheduleUpdate()" /></label>
        </div>
        <div class="row2">
          <label>Settlement Date <input id="settlement_date" type="date" value="2026-07-15" onchange="scheduleUpdate()" /></label>
          <label>Ex-Div Window (days) <input id="ex_div" type="number" min="0" max="60" value="15" oninput="scheduleUpdate()" /></label>
        </div>

        <div class="group-header"><span class="group-title">Conventions</span></div>
        <div class="row2">
          <label>Day-Count
            <select id="daycount" onchange="scheduleUpdate()">
              <option value="ACT/ACT_ICMA">ACT/ACT (ICMA)</option>
              <option value="ACT/ACT_ISDA">ACT/ACT (ISDA)</option>
              <option value="ACT/365F">ACT/365 Fixed</option>
              <option value="ACT/360">ACT/360</option>
              <option value="30/360_US">30/360 (US)</option>
              <option value="30E/360">30E/360</option>
              <option value="30E/360_ISDA">30E/360 (ISDA)</option>
            </select>
          </label>
          <label>Frequency
            <select id="freq" onchange="scheduleUpdate()">
              <option value="SEMI_ANNUAL">Semi-Annual</option>
              <option value="ANNUAL">Annual</option>
              <option value="QUARTERLY">Quarterly</option>
              <option value="MONTHLY">Monthly</option>
              <option value="ZERO">Zero Coupon</option>
            </select>
          </label>
        </div>
        <label>Holiday Calendar
          <select id="calendar" onchange="scheduleUpdate()">
            <option value="IN_FIMMDA">India (FIMMDA)</option>
            <option value="US_SIFMA">US (SIFMA)</option>
            <option value="WEEKEND">Weekends Only</option>
          </select>
        </label>

        <div class="group-header"><span class="group-title">Primary Demand</span></div>
        <div class="row2">
          <label>Demand Model
            <select id="demand_model" onchange="scheduleUpdate()">
              <option value="LOGISTIC">Logistic S-Curve</option>
              <option value="LINEAR">Linear Demand</option>
              <option value="ISOELASTIC">Isoelastic</option>
            </select>
          </label>
          <label>Target Issue Size <input id="supply" type="number" min="1" step="10" value="500" oninput="scheduleUpdate()" /></label>
        </div>
        <button class="btn" onclick="runAnalysis()">Recalculate Now</button>
        <p class="auto-hint">Updates automatically as you edit inputs</p>
      </aside>

      <section class="panel workspace">
        <div id="err-banner" class="err-banner"></div>
        <div id="summary-bar" class="summary-bar">Calculating valuation and primary clearing metrics...</div>
        <div id="kpis" class="kpis"></div>

        <div class="charts">
          <div class="chart-box">
            <div class="chart-title">Price–Yield Convexity <span>25-tick SIMD</span></div>
            <div class="chart-legend">
              <span class="lg-item"><span class="lg-dot" style="background:#1e40af"></span>Clean Price %</span>
              <span class="lg-item"><span class="lg-dot" style="background:#b45309"></span>Current Quote</span>
            </div>
            <svg id="chart-convexity" class="viz" viewBox="0 0 360 176"></svg>
          </div>
          <div class="chart-box">
            <div class="chart-title">Key-Rate DV01 (KR01) <span id="kr-sum-label"></span></div>
            <div class="chart-legend">
              <span class="lg-item"><span class="lg-sq" style="background:#2563eb"></span>DV01 Sensitivity per Bucket</span>
            </div>
            <svg id="chart-kr01" class="viz" viewBox="0 0 360 176"></svg>
          </div>
          <div class="chart-box">
            <div class="chart-title">Demand Q(P) &amp; Clearing <span id="clear-label"></span></div>
            <div class="chart-legend">
              <span class="lg-item"><span class="lg-dot" style="background:#0f766e"></span>Demand</span>
              <span class="lg-item"><span class="lg-dot" style="background:#b45309"></span>Clearing</span>
              <span class="lg-item"><span class="lg-dot" style="background:#1e40af"></span>Opt Proceeds</span>
              <span class="lg-item"><span class="lg-dash"></span>Supply</span>
            </div>
            <svg id="chart-demand" class="viz" viewBox="0 0 360 176"></svg>
          </div>
        </div>

        <div class="tabs-bar">
          <div class="tabs">
            <button id="tab-btn-schedule" class="tab-btn active" onclick="switchTab('schedule', this)">Cash-Flow Schedule</button>
            <button class="tab-btn" onclick="switchTab('json', this)">Deterministic JSON Audit</button>
          </div>
          <div class="tab-actions">
            <span class="tab-hint" id="conv-hint">50-digit Decimal</span>
            <button type="button" class="mini-btn" onclick="downloadCsv()">Export CSV</button>
            <button type="button" class="mini-btn" id="copy-json-btn" onclick="copyJson()">Copy JSON</button>
          </div>
        </div>

        <div id="tab-schedule" class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th><th>Accrual Start</th><th>Accrual End</th><th>Pay Date</th>
                <th>Alpha</th><th>Rate</th><th>Coupon</th><th>Principal</th><th>Total</th><th>Status</th>
              </tr>
            </thead>
            <tbody id="schedule-body"></tbody>
          </table>
        </div>
        <div id="tab-json" style="display:none;"><pre id="output"></pre></div>
      </section>
    </div>
  </main>

  <script>
    const PRESETS = {
      GSEC: { face: 100, couponPct: '7.18', issue: '2023-08-14', mat: '2033-08-14', ytmPct: '7.05', cleanPx: '100.71', mode: 'ytm', dc: 'ACT/ACT_ICMA', freq: 'SEMI_ANNUAL', cal: 'IN_FIMMDA', ex: 15, note: '', extra: {} },
      STEPUP: {
        face: 1000, couponPct: '8.10', issue: '2025-02-01', mat: '2030-06-15', ytmPct: '8.35', cleanPx: '100.50', mode: 'ytm', dc: '30/360_US', freq: 'SEMI_ANNUAL', cal: 'WEEKEND', ex: 0,
        note: 'Short front stub (first coupon 2025-06-15); coupon steps up from 8.10% to 8.65% on 2027-06-15.',
        extra: { first_coupon_date: '2025-06-15', coupon_schedule: [{ effective_date: '2025-02-01', annual_rate: '0.0810' }, { effective_date: '2027-06-15', annual_rate: '0.0865' }] }
      },
      AMORT: {
        face: 100000, couponPct: '9.25', issue: '2025-01-15', mat: '2031-01-15', ytmPct: '9.10', cleanPx: '100.37', mode: 'ytm', dc: 'ACT/365F', freq: 'QUARTERLY', cal: 'IN_FIMMDA', ex: 0,
        note: 'Amortizes 25% principal annually on Jan 15 (2028, 2029, 2030) with final 25% at maturity.',
        extra: { amortization_schedule: [{ payment_date: '2028-01-15', principal_fraction: '0.25' }, { payment_date: '2029-01-15', principal_fraction: '0.25' }, { payment_date: '2030-01-15', principal_fraction: '0.25' }] }
      },
      FRN: {
        face: 1000, couponPct: '0.00', issue: '2025-03-31', mat: '2029-03-31', ytmPct: '8.15', cleanPx: '100.47', mode: 'ytm', dc: 'ACT/360', freq: 'QUARTERLY', cal: 'WEEKEND', ex: 0,
        note: 'Floating Index 6.40% + 185 bps (8.25% base) with forward resets hitting Floor 7.50% & Cap 9.50%.',
        extra: { accrual_adjusted: true, end_of_month: true, floating_spec: { index_rate: '0.0640', spread_bps: '185', multiplier: '1.0', floor_rate: '0.0750', cap_rate: '0.0950', forward_rates: { '2026-09-30': '0.0520', '2026-12-31': '0.0580', '2027-06-30': '0.0810', '2028-06-30': '0.0790' } } }
      },
      CALLABLE: {
        face: 100, couponPct: '7.90', issue: '2024-05-10', mat: '2034-05-10', ytmPct: '7.50', cleanPx: '102.25', mode: 'price', dc: 'ACT/ACT_ISDA', freq: 'ANNUAL', cal: 'WEEKEND', ex: 0,
        note: 'Callable @ 101.00% (2029-05-10) and @ 100.50% (2031-05-10). Quoted by Clean Price % -> solves YTM & YTW.',
        extra: { call_schedule: [{ exercise_date: '2029-05-10', price_pct: '101.00' }, { exercise_date: '2031-05-10', price_pct: '100.50' }] }
      },
      PUTTABLE: {
        face: 1000, couponPct: '9.60', issue: '2026-01-24', mat: '2028-01-24', ytmPct: '10.98', cleanPx: '98.50', mode: 'price', dc: '30E/360', freq: 'MONTHLY', cal: 'IN_FIMMDA', ex: 15,
        note: 'Monthly retail NCD with active 15-day ex-dividend negative accrued, 100.50% redemption, and Put @ 101.00% (2027-07-24).',
        extra: { redemption_pct: '100.50', put_schedule: [{ exercise_date: '2027-07-24', price_pct: '101.00' }] }
      },
      ZERO: { face: 1000, couponPct: '0.00', issue: '2024-01-15', mat: '2032-01-15', ytmPct: '7.10', cleanPx: '68.10', mode: 'ytm', dc: 'ACT/365F', freq: 'ZERO', cal: 'WEEKEND', ex: 0, note: '', extra: {} }
    };

    let activeExtra = {};
    let quoteMode = 'ytm';
    let updateTimer = null;
    let lastSchedule = [];
    let lastJsonText = '';

    function setQuoteMode(mode, skipRun = false) {
      quoteMode = mode;
      document.getElementById('mode-ytm').classList.toggle('active', mode === 'ytm');
      document.getElementById('mode-px').classList.toggle('active', mode === 'price');
      document.getElementById('ytm-wrap').style.display = mode === 'ytm' ? 'grid' : 'none';
      document.getElementById('px-wrap').style.display = mode === 'price' ? 'grid' : 'none';
      if (!skipRun) runAnalysis();
    }

    function nudgeQuote(delta) {
      const id = quoteMode === 'ytm' ? 'ytm_pct' : 'clean_px_input';
      const el = document.getElementById(id);
      const val = (parseFloat(el.value) || 0) + delta;
      el.value = val.toFixed(2);
      runAnalysis();
    }

    function scheduleUpdate() {
      clearTimeout(updateTimer);
      updateTimer = setTimeout(runAnalysis, 160);
    }

    function applyPreset() {
      const p = PRESETS[document.getElementById('preset').value];
      document.getElementById('face').value = p.face;
      document.getElementById('coupon_pct').value = p.couponPct;
      document.getElementById('issue_date').value = p.issue;
      document.getElementById('maturity_date').value = p.mat;
      document.getElementById('ytm_pct').value = p.ytmPct;
      document.getElementById('clean_px_input').value = p.cleanPx;
      document.getElementById('daycount').value = p.dc;
      document.getElementById('freq').value = p.freq;
      document.getElementById('calendar').value = p.cal;
      document.getElementById('ex_div').value = p.ex;
      const noteEl = document.getElementById('preset-note');
      if (p.note) {
        noteEl.textContent = p.note;
        noteEl.style.display = 'block';
      } else {
        noteEl.style.display = 'none';
      }
      activeExtra = p.extra || {};
      setQuoteMode(p.mode || 'ytm', true);
      runAnalysis();
    }

    function switchTab(name, btn) {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('tab-schedule').style.display = name === 'schedule' ? 'block' : 'none';
      document.getElementById('tab-json').style.display = name === 'json' ? 'block' : 'none';
    }

    function downloadCsv() {
      if (!lastSchedule.length) return;
      const headers = ['period_index', 'accrual_start', 'accrual_end', 'payment_date', 'year_fraction', 'coupon_rate', 'coupon_amount', 'principal_amount', 'total_amount', 'is_stub', 'is_ex_dividend'];
      const rows = [headers.join(','), ...lastSchedule.map(cf => headers.map(h => cf[h]).join(','))];
      const blob = new Blob([rows.join('\\n')], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = document.getElementById('preset').value.toLowerCase() + '_schedule.csv';
      a.click();
      URL.revokeObjectURL(url);
    }

    async function copyJson() {
      if (!lastJsonText) return;
      try {
        await navigator.clipboard.writeText(lastJsonText);
        const btn = document.getElementById('copy-json-btn');
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = 'Copy JSON'; }, 1200);
      } catch (_) {}
    }

    async function postJson(url, payload) {
      const res = await fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ? JSON.stringify(data.detail) : ('HTTP ' + res.status));
      return data;
    }

    function evalDemandLocal(model, p, spec) {
      if (model === 'LINEAR') return Math.max(0, spec.intercept - spec.slope * p);
      if (model === 'ISOELASTIC') return spec.scale * Math.pow(Math.max(p, 1), spec.elasticity);
      const ex = Math.max(-60, Math.min(60, spec.alpha + spec.beta * (p - spec.reference_price)));
      return spec.max_demand / (1.0 + Math.exp(ex));
    }

    function gridLines(padL, W, padR, padT, H, padB) {
      return [0.25, 0.5, 0.75].map(f => {
        const y = (padT + f * (H - padT - padB)).toFixed(1);
        return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="2 3"/>`;
      }).join('');
    }

    function drawConvexitySvg(points, curY, curP) {
      const svg = document.getElementById('chart-convexity');
      const W = 360, H = 176, padL = 42, padR = 14, padT = 14, padB = 26;
      const ys = points.map(d => d.y);
      const ps = points.map(d => d.p);
      const yMin = Math.min(...ys), yMax = Math.max(...ys);
      const pMin = Math.min(...ps) * 0.995, pMax = Math.max(...ps) * 1.005;
      const sx = y => padL + ((y - yMin) / (yMax - yMin || 1)) * (W - padL - padR);
      const sy = p => H - padB - ((p - pMin) / (pMax - pMin || 1)) * (H - padT - padB);
      const pathD = points.map((d, i) => `${i === 0 ? 'M' : 'L'}${sx(d.y).toFixed(1)},${sy(d.p).toFixed(1)}`).join(' ');
      svg.innerHTML = `
        ${gridLines(padL, W, padR, padT, H, padB)}
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H-padB}" stroke="#cbd5e1"/>
        <line x1="${padL}" y1="${H-padB}" x2="${W-padR}" y2="${H-padB}" stroke="#cbd5e1"/>
        <path d="${pathD}" fill="none" stroke="#1e40af" stroke-width="2.1"/>
        <circle cx="${sx(curY).toFixed(1)}" cy="${sy(curP).toFixed(1)}" r="4.2" fill="#b45309" stroke="#ffffff" stroke-width="1.5">
          <title>Current Quote: YTM ${(curY*100).toFixed(3)}%, Clean ${curP.toFixed(3)}%</title>
        </circle>
        <text x="${padL}" y="${H-8}" fill="#64748b" font-size="10" font-family="monospace">${(yMin*100).toFixed(2)}%</text>
        <text x="${W-padR}" y="${H-8}" text-anchor="end" fill="#64748b" font-size="10" font-family="monospace">${(yMax*100).toFixed(2)}%</text>
        <text x="5" y="${padT+8}" fill="#64748b" font-size="10" font-family="monospace">${pMax.toFixed(1)}</text>
        <text x="5" y="${H-padB}" fill="#64748b" font-size="10" font-family="monospace">${pMin.toFixed(1)}</text>`;
    }

    function drawKr01Svg(buckets) {
      const svg = document.getElementById('chart-kr01');
      const W = 360, H = 176, padL = 16, padR = 12, padT = 18, padB = 26;
      const entries = Object.entries(buckets).map(([k, v]) => [k, Number(v)]);
      const maxAbs = Math.max(1e-6, ...entries.map(([, v]) => Math.abs(v)));
      const bw = (W - padL - padR) / entries.length;
      const baseZero = H - padB;
      const bars = entries.map(([k, v], i) => {
        const bh = (Math.abs(v) / maxAbs) * (H - padT - padB - 10);
        const x = padL + i * bw + bw * 0.2;
        const w = bw * 0.6;
        const y = baseZero - bh;
        const label = Math.abs(v) < 1 ? v.toFixed(4) : v.toFixed(2);
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" fill="#2563eb"><title>${k} Bucket DV01: ${v.toFixed(6)}</title></rect>
                <text x="${(x + w/2).toFixed(1)}" y="${H-8}" text-anchor="middle" fill="#64748b" font-size="10" font-family="monospace">${k}</text>
                <text x="${(x + w/2).toFixed(1)}" y="${Math.max(12, y-4).toFixed(1)}" text-anchor="middle" fill="#334155" font-size="9" font-family="monospace">${label}</text>`;
      }).join('');
      svg.innerHTML = `${gridLines(padL, W, padR, padT, H, padB)}<line x1="${padL}" y1="${baseZero}" x2="${W-padR}" y2="${baseZero}" stroke="#cbd5e1"/>${bars}`;
    }

    function drawDemandSvg(model, spec, clearP, supply, optP) {
      const svg = document.getElementById('chart-demand');
      const W = 360, H = 176, padL = 42, padR = 14, padT = 14, padB = 26;
      const pLo = Math.max(10, clearP - 10), pHi = clearP + 10;
      const pts = [];
      for (let i = 0; i <= 40; i++) {
        const p = pLo + (i / 40) * (pHi - pLo);
        pts.push({ p, q: evalDemandLocal(model, p, spec) });
      }
      const qMax = Math.max(supply * 1.15, ...pts.map(d => d.q), 10);
      const sx = p => padL + ((p - pLo) / (pHi - pLo || 1)) * (W - padL - padR);
      const sy = q => H - padB - (q / qMax) * (H - padT - padB);
      const pathD = pts.map((d, i) => `${i === 0 ? 'M' : 'L'}${sx(d.p).toFixed(1)},${sy(d.q).toFixed(1)}`).join(' ');
      const ySup = sy(supply).toFixed(1);
      svg.innerHTML = `
        ${gridLines(padL, W, padR, padT, H, padB)}
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H-padB}" stroke="#cbd5e1"/>
        <line x1="${padL}" y1="${H-padB}" x2="${W-padR}" y2="${H-padB}" stroke="#cbd5e1"/>
        <line x1="${padL}" y1="${ySup}" x2="${W-padR}" y2="${ySup}" stroke="#b91c1c" stroke-dasharray="4 3"/>
        <path d="${pathD}" fill="none" stroke="#0f766e" stroke-width="2.1"/>
        <circle cx="${sx(clearP).toFixed(1)}" cy="${sy(supply).toFixed(1)}" r="4.2" fill="#b45309" stroke="#ffffff" stroke-width="1.5">
          <title>Clearing Price: ${clearP.toFixed(3)}%</title>
        </circle>
        <circle cx="${sx(optP).toFixed(1)}" cy="${sy(Math.min(supply, evalDemandLocal(model, optP, spec))).toFixed(1)}" r="3.8" fill="#1e40af" stroke="#ffffff" stroke-width="1.2">
          <title>Proceeds-Optimal Price: ${optP.toFixed(3)}%</title>
        </circle>
        <text x="${padL}" y="${H-8}" fill="#64748b" font-size="10" font-family="monospace">${pLo.toFixed(1)}</text>
        <text x="${W-padR}" y="${H-8}" text-anchor="end" fill="#64748b" font-size="10" font-family="monospace">${pHi.toFixed(1)}</text>
        <text x="5" y="${padT+8}" fill="#64748b" font-size="10" font-family="monospace">${qMax.toFixed(0)}</text>
        <text x="${W-padR}" y="${Math.max(12, Number(ySup)-4)}" text-anchor="end" fill="#b91c1c" font-size="9" font-family="monospace">Supply ${supply}</text>`;
    }

    async function runAnalysis() {
      const errBanner = document.getElementById('err-banner');
      const badge = document.getElementById('status-badge');
      const dot = document.getElementById('status-dot');
      const t0 = performance.now();
      errBanner.style.display = 'none';
      dot.classList.remove('err');
      badge.textContent = 'Computing...';
      try {
        const settle = document.getElementById('settlement_date').value;
        const couponDec = (parseFloat(document.getElementById('coupon_pct').value) || 0) / 100.0;
        const target_supply = parseFloat(document.getElementById('supply').value);
        const demand_model = document.getElementById('demand_model').value;
        const bond = {
          bond_id: document.getElementById('preset').value + '-WB',
          face_value: document.getElementById('face').value,
          coupon_rate: couponDec.toFixed(6),
          issue_date: document.getElementById('issue_date').value,
          maturity_date: document.getElementById('maturity_date').value,
          frequency: document.getElementById('freq').value,
          day_count: document.getElementById('daycount').value,
          business_day_convention: "MODIFIED_FOLLOWING",
          calendar: document.getElementById('calendar').value,
          ex_dividend_days: parseInt(document.getElementById('ex_div').value || "0", 10),
          ...activeExtra
        };
        const curve = {
          curve_id: "SOVEREIGN_ZERO",
          interpolation: "LOG_LINEAR_DF",
          compounding: "CONTINUOUS",
          points: [
            {tenor_years: 0.25, rate: 0.0645},
            {tenor_years: 0.50, rate: 0.0655},
            {tenor_years: 1.00, rate: 0.0668},
            {tenor_years: 2.00, rate: 0.0682},
            {tenor_years: 5.00, rate: 0.0704},
            {tenor_years: 10.0, rate: 0.0718},
            {tenor_years: 20.0, rate: 0.0725},
            {tenor_years: 30.0, rate: 0.0729}
          ]
        };

        const pricePayload = { bond, settlement_date: settle, curve };
        if (quoteMode === 'ytm') {
          pricePayload.ytm = ((parseFloat(document.getElementById('ytm_pct').value) || 0) / 100.0).toFixed(8);
        } else {
          pricePayload.clean_price_pct = document.getElementById('clean_px_input').value;
        }

        const priceRes = await postJson('/v1/price', pricePayload);
        const solvedYtm = Number(priceRes.ytm);
        const refP = Number(priceRes.clean_price_pct);

        // Keep the inactive input box synchronized with the solved counterpart
        if (quoteMode === 'ytm') {
          document.getElementById('clean_px_input').value = refP.toFixed(2);
        } else {
          document.getElementById('ytm_pct').value = (solvedYtm * 100).toFixed(2);
        }

        const demand_spec = {
          model_type: demand_model,
          reference_price: refP,
          target_supply,
          max_demand: 1200.0,
          alpha: -0.2,
          beta: 0.85,
          intercept: 9.0 * refP + 600.0,
          slope: 9.0,
          scale: 600.0 * Math.pow(Math.max(refP, 1.0), 2.35),
          elasticity: -2.35
        };

        const batchYields = Array.from({length: 25}, (_, i) => Math.max(-0.05, solvedYtm + (i - 12) * 0.0025));
        const [krRes, elastRes, schedRes, batchRes] = await Promise.all([
          postJson('/v1/risk/key-rate-dv01', { bond, settlement_date: settle, curve }),
          postJson('/v1/elasticity/analyze', { bond, settlement_date: settle, eval_ytm: solvedYtm, demand_spec }),
          postJson('/v1/schedule', { bond, settlement_date: settle }),
          postJson('/v1/price/batch', { settlement_date: settle, items: batchYields.map(y => ({ bond, ytm: y })) })
        ]);

        const parDiff = refP - 100.0;
        const parPhrase = Math.abs(parDiff) < 0.005 ? 'at par (100.00%)' : (parDiff > 0 ? `at a +${parDiff.toFixed(2)}% premium to par` : `at a ${Math.abs(parDiff).toFixed(2)}% discount to par`);
        const accVal = Number(priceRes.accrued_interest);
        const accPhrase = accVal < 0 ? `ex-dividend (negative accrued ${accVal.toFixed(2)})` : `cum-dividend (+${accVal.toFixed(2)} accrued)`;
        document.getElementById('summary-bar').innerHTML =
          `Trading <strong>${parPhrase}</strong> and <strong>${accPhrase}</strong>. ` +
          `A +100 bps rate jump reduces dirty price by ~<strong>${Number(priceRes.modified_duration).toFixed(2)}%</strong>. ` +
          `Demand is <strong>${elastRes.regime.toLowerCase()}</strong> (E<sub>P</sub> = ${Number(elastRes.price_elasticity).toFixed(2)}): ` +
          `${target_supply} units clear at <strong>${Number(elastRes.clearing_clean_price).toFixed(2)}%</strong> (` +
          `<strong>${(Number(elastRes.clearing_ytm)*100).toFixed(2)}%</strong> yield, ${Number(elastRes.bid_to_cover).toFixed(2)}x bid/cover).`;

        const kpiData = [
          ['Clean Price %', refP.toFixed(4) + '%', 'Dirty: ' + Number(priceRes.dirty_price).toFixed(4), 'Quoted price excluding accrued interest (% of face value).'],
          ['Accrued Interest', accVal.toFixed(4), 'Remaining flows: ' + priceRes.remaining_cash_flows, 'Coupon interest earned since last coupon (negative during ex-dividend window).'],
          ['Yield (YTM / YTW)', (solvedYtm * 100).toFixed(4) + '%', 'Worst: ' + (priceRes.ytw !== null ? (Number(priceRes.ytw) * 100).toFixed(4) + '%' : 'N/A'), 'Annualized yield to maturity and yield-to-worst across embedded calls/puts.'],
          ['Mod Duration', Number(priceRes.modified_duration).toFixed(4), 'Convexity: ' + Number(priceRes.convexity).toFixed(2), 'Approximate % price decline per +1% (+100 bps) rise in yield.'],
          ['DV01 (per bond)', Number(priceRes.dv01).toFixed(5), 'Macaulay: ' + Number(priceRes.macaulay_duration).toFixed(4) + ' yrs', 'Dollar/currency price change for a +1 bp (0.01%) yield increase.'],
          ['Curve Spreads', Number(priceRes.z_spread_bps).toFixed(2) + ' bps', 'G-Spd: ' + Number(priceRes.g_spread_bps).toFixed(2) + ' bps', 'Z-spread over sovereign zero curve and G-spread vs maturity point.'],
          ['Price Elasticity', Number(elastRes.price_elasticity).toFixed(2), elastRes.regime + ' · E_y=' + Number(elastRes.yield_elasticity).toFixed(2), '% change in investor demand per 1% increase in bond price.'],
          ['Clearing Price', Number(elastRes.clearing_clean_price).toFixed(3) + '%', 'YTM ' + (Number(elastRes.clearing_ytm)*100).toFixed(3) + '% · ' + Number(elastRes.bid_to_cover).toFixed(2) + 'x', 'Highest clean price at which cumulative demand covers target issue size.']
        ];
        document.getElementById('kpis').innerHTML = kpiData.map(([k, v, s, tip]) =>
          `<div class="kpi"><div class="k">${k}<span class="help" title="${tip}">?</span></div><div class="v">${v}</div><div class="s">${s}</div></div>`
        ).join('');

        const face = Number(bond.face_value);
        drawConvexitySvg(batchRes.map(r => ({ y: r.ytm, p: (r.clean_price / face) * 100 })), solvedYtm, refP);
        document.getElementById('kr-sum-label').textContent = 'Sum ' + Number(krRes.sum_key_rate_dv01).toFixed(4);
        drawKr01Svg(krRes.key_rate_dv01s);
        document.getElementById('clear-label').textContent = 'Opt ' + Number(elastRes.proceeds_optimal_price).toFixed(2) + '%';
        drawDemandSvg(demand_model, demand_spec, Number(elastRes.clearing_clean_price), target_supply, Number(elastRes.proceeds_optimal_price));

        lastSchedule = schedRes;
        const remCount = schedRes.filter(cf => cf.payment_date > settle).length;
        document.getElementById('tab-btn-schedule').textContent = `Cash-Flow Schedule (${remCount} upcoming / ${schedRes.length} total)`;
        document.getElementById('conv-hint').textContent = `${bond.day_count} · ${bond.frequency} · 50-digit Decimal`;

        document.getElementById('schedule-body').innerHTML = schedRes.map(cf => {
          const isSettled = cf.payment_date <= settle;
          const flags = [
            isSettled ? '<span class="pill settled">SETTLED</span>' : '',
            cf.is_stub ? '<span class="pill stub">STUB</span>' : '',
            cf.is_ex_dividend ? '<span class="pill exdiv">EX-DIV</span>' : ''
          ].filter(Boolean).join(' ');
          return `<tr class="${isSettled ? 'settled' : ''}">
            <td>${cf.period_index}</td><td>${cf.accrual_start}</td><td>${cf.accrual_end}</td><td>${cf.payment_date}</td>
            <td>${Number(cf.year_fraction).toFixed(6)}</td><td>${(Number(cf.coupon_rate)*100).toFixed(3)}%</td>
            <td>${Number(cf.coupon_amount).toFixed(4)}</td><td>${Number(cf.principal_amount).toFixed(4)}</td>
            <td>${Number(cf.total_amount).toFixed(4)}</td><td>${flags || 'UPCOMING'}</td>
          </tr>`;
        }).join('');

        lastJsonText = JSON.stringify({ valuation: priceRes, key_rate_dv01: krRes, elasticity: elastRes }, null, 2);
        document.getElementById('output').textContent = lastJsonText;
        const dt = (performance.now() - t0).toFixed(1);
        badge.textContent = `Deterministic OK · ${dt} ms`;
      } catch (err) {
        errBanner.style.display = 'block';
        errBanner.textContent = 'Input / Calculation Error: ' + err.message;
        dot.classList.add('err');
        badge.textContent = 'Check Inputs';
      }
    }

    window.addEventListener('DOMContentLoaded', applyPreset);
  </script>
</body>
</html>
"""
