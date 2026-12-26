# RiskLens — Interactive Portfolio Risk Analytics & Stress Testing

RiskLens is a Python portfolio market-risk platform for **NSE-listed stocks and ETFs**. It pulls **real historical market prices** through the latest completed trading session, verifies and repairs gaps/errors against **official NSE daily bhavcopy archives**, estimates **Value at Risk (VaR)** and **Expected Shortfall (ES)** across **four quantitative models**, validates them with regulatory and statistical backtests, runs historical and hypothetical stress tests, and presents everything in an interactive **Streamlit + Plotly** dashboard.

![RiskLens dashboard](docs/images/dashboard.png)

> Educational portfolio project. It is **not** investment advice, and risk estimates are **not** guaranteed bounds on future losses.

## What Makes RiskLens Different

- **Real, verified market data (no synthetic fill):** Combines Yahoo Finance adjusted closes (for splits/dividends) with **official NSE bhavcopy verification** (`nsearchives.nseindia.com`). Any issue that cannot be confirmed blocks the calculation instead of silently guessing.
  - Caught a real **100× double-split error** on `GOLDBEES.NS` (Dec 2019), a false NSE holiday row (`15 Jan 2026`), missing weekend/normal sessions, and **two live missing `GOLDBEES.NS` closes on `18 Dec` & `21 Dec 2026`**.
- **Dynamic updates + reproducible snapshot mode:** Defaults to the latest completed NSE session (`END_DATE = None`), with `--end 2026-11-30` to reproduce the original Stage 1b/4 case-study snapshot anytime and `--update-symbols` to refresh NSE's equity/ETF & symbol-change master lists.
- **Four VaR & ES models (95% & 99%, 252d & 500d, strictly zero look-ahead):**
  - **Historical Simulation** (`PERCENTILE.INC` linear interpolation + empirical tail average)
  - **Parametric Normal** (equal-weighted volatility, Gaussian tails)
  - **EWMA Normal** (`λ = 0.94`, zero mean, Gaussian tails)
  - **Filtered Historical Simulation (`FHS`)** (causal EWMA volatility scaling + empirical standardized shocks — Hull & White, 1998)
- **Rigorous model validation:** Kupiec POF LR test, **exact binomial coverage test**, Christoffersen independence & conditional coverage (textbook χ² + 5,000-draw simulated p-values), **Basel 250-day 99% Traffic Light** (with capital multiplier `3.00x`–`4.00x`), and **Acerbi–Szekely `Z1`/`Z2` Expected Shortfall backtest**.
- **Portfolio & stress analytics:** Risk contributions (`w_i (C w)_i / σ_p`), Sharpe/Sortino/Calmar (editable INR `rf%`), **daily rebalancing vs. buy-and-hold** with one-way turnover & trading-cost slider (`0–50 bps`), 7 historical crises, hypothetical shocks (including `Hybrid` ETFs), and normal-vs-volatile correlation regimes.
- **Strict safety & isolation:** Atomic file swaps (`outputs.py`) protect the last validated outputs on failure; SHA-256 data gates prevent stale/edited CSV reuse; custom-portfolio backtests never borrow the baseline portfolio's results.
- **Exports:** Self-contained offline HTML reports, summary CSV, and a **14-CSV full analytics ZIP bundle** scoped strictly to the active portfolio.

## Key Verified Findings (`01 Jan 2018 – 24 Dec 2026`)

Equal-weight demonstration portfolio (`20%` each: HDFC Bank, TCS, Reliance Industries, Sun Pharma, Nippon India Gold ETF; `2,226` clean trading days, `2,225` daily returns):

- **Performance & diversification:** Total return **251.1%** (**15.3%** annualised), volatility **14.2%**, max drawdown **−28.0%** (`17 Jan` → `23 Mar 2020`), Sharpe **0.63** / Sortino **0.90** / Calmar **0.55** at `rf = 6.50%` (Sharpe **1.07** at `rf = 0%`). Reliance contributes **27.9%** of portfolio risk with 20% of capital; Gold ETF contributes **5.8%**.
- **Rebalancing vs. buy-and-hold:** Daily rebalancing earned **251.1%** (`112%` one-way annual turnover; **247.6%** at 10 bps cost) vs. **206.8%** buy-and-hold.
- **99% VaR & ES backtest (`1,725` forecasts, `15 Jan 2020 – 24 Dec 2026`, `17.2` expected):**

| Model (252d / 500d) | Exceptions | Kupiec `p` | Exact Binom `p` | Basel 250d | Mean `L/ES` | `Z1` | `Z2` (ref `-0.43`) |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| **Normal (252d)** | 28 | `0.017` | `0.015` | 6 **Yellow** (`3.50x`) | `1.40x` | `-0.40` | `-1.28` Below ref |
| **EWMA (252d)** | 36 | `< 0.001` | `< 0.001` | 5 **Yellow** (`3.40x`) | `1.13x` | `-0.13` | `-1.35` Below ref |
| **Historical (252d)** | 20 | `0.516` | `0.467` | 4 **Green** (`3.00x`) | `1.26x` | `-0.26` | `-0.46` Below ref |
| **FHS (252d)** | **19** | **`0.677`** | **`0.628`** | **3 Green** (`3.00x`) | `1.13x` | `-0.13` | **`-0.24` Within ref** |
| **FHS (500d)** | **20** | **`0.516`** | **`0.467`** | **2 Green** (`3.00x`) | **`0.99x`** | **`+0.01`** | **`-0.14` Within ref** |

> *Takeaway:* Adding EWMA volatility **alone** lowered severity (`Z1: −0.40 → −0.13`) but **increased** 99% exceptions (`28 → 36`) under Gaussian tails. Empirical fat tails **alone** (`Historical 252d`) passed Kupiec but stayed below the ES `Z2` reference (`−0.46 < −0.43`). Combining **both** (`FHS`) passed coverage, clustering, Basel Green, and ES diagnostics on this sample. *(Not rejected ≠ proof of future accuracy.)*

- **Stress & regimes:** Worst historical episode was **COVID-19 crash 2020 (−27.2%, −INR 2,72,214)**; average pairwise correlation jumped from **0.12** on normal days to **0.36** on volatile days (volatility **2.8×** higher). Full-period excess kurtosis is **13.70** (normal: `0`).

## Architecture

| Path | Responsibility |
| --- | --- |
| `app.py` | Streamlit dashboard UI only (zero financial formulas) |
| `run_stage1.py` – `run_stage4.py` | CLI pipeline scripts (data, analytics, VaR/ES, backtesting & stress) |
| `risklens/data_provider.py` | Pluggable real market-data provider boundary (`RISKLENS_DATA_PROVIDER`) & dynamic date helpers |
| `risklens/data_loader.py`, `nse_data.py`, `custom_data.py` | Caching, SHA-256 tamper checks, NSE bhavcopy/symbol-list sync, custom-asset verification |
| `risklens/validation.py`, `cleaning.py`, `clean_data.py` | Issue flagging, NSE-backed repair, auto-verification, Stage 1→4 data gate |
| `risklens/analytics.py` | Returns, covariance, correlation, max drawdown, risk contributions, Sharpe/Sortino/Calmar, rebalancing vs. buy-and-hold |
| `risklens/risk_models.py` | Historical, Normal, EWMA, and causal **FHS** VaR/ES + bootstrap uncertainty |
| `risklens/backtesting.py`, `stress.py` | Kupiec, exact binomial, Christoffersen, **Basel traffic light**, **Acerbi–Szekely Z1/Z2**, crises, shocks, regimes |
| `risklens/dashboard.py`, `dashboard_report.py`, `*_report.py`, `*_charts.py` | Orchestration, Plotly charts, offline HTML reports, CSV & 14-CSV ZIP export |
| `risklens/outputs.py` | Atomic all-or-nothing file replacement and rollback |
| `reference/` | Audited Stage 1b NSE closes, symbol list (`3,036`), symbol changes (`577`, 0 self-loops) |
| `tests/` | Automated offline test suite (`299` tests, hand-checked math & failure injection) |
| `docs/` | Stage methodologies, data investigation, [case study](docs/case_study.md), [interview Q&A](docs/interview_qa.md), [CV bullets](docs/cv_bullets.md) |
| `data/`, `outputs/` | Generated locally on run (gitignored) |

## Installation & Quick Start

Requires **Python 3.11+**.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1            # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt

python run_stage1.py --update-symbols # optional: refresh NSE symbol & change lists
python run_stage1.py                  # download & NSE-verify real data through latest session
python run_stage4.py                  # generate baseline backtest & stress outputs
python -m streamlit run app.py        # open http://localhost:8501
```

Additional CLI options:
- `python run_stage1.py --refresh` — force fresh provider download (previous raw file backed up).
- `python run_stage1.py --end 2026-11-30` — reproduce the original Stage 1b/4 snapshot.
- `python run_stage2.py` / `python run_stage3.py` — generate standalone Stage 2 / Stage 3 reports.

## Testing

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

All tests run offline using hand-calculated fixtures, published statistical tables (Kupiec 1995), synthetic test markets, and simulated failure injection (locked files, network drops, edited CSVs, Ctrl+C).

## Data Sources, Licensing & Limitations

- **Personal/educational use:** Historical adjusted closes come from Yahoo Finance via `yfinance` and are **not committed to this repository**. Official daily bhavcopies and symbol lists come from NSE's public archive. Do **not** deploy a public multi-user scraping service on Yahoo Finance — plug a licensed API adapter into `risklens/data_provider.py` (`RISKLENS_DATA_PROVIDER`) before public hosting.
- **Known limitations:** Selection/survivorship bias on chosen portfolios; thin 99% Historical tails (`252d` ≈ `2–3` days); custom assets get targeted NSE checks rather than every-date audits (demergers `< 20%` are undetected); Reliance's `20 Jul 2023` Jio Financial demerger adjustment is ~1.5 pp off on Yahoo; liquidity, price limits, and intraday losses are not modelled; Acerbi–Szekely `Ref 5%` uses a Gaussian benchmark rather than an exact distribution-free p-value.

Further reading: [Data Investigation](docs/data_investigation.md) · [Case Study](docs/case_study.md) · [Interview Q&A](docs/interview_qa.md) · [CV Bullets](docs/cv_bullets.md) · [Safe Saving](docs/safe_saving.md)

**Built by Japneet Singh Bhalla** · MIT License
