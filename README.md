# RiskLens — Interactive Portfolio Risk Analytics & Stress Testing

RiskLens is a full-stack quantitative market-risk platform for **NSE-listed stocks and ETFs**. It combines **real historical market prices** verified against **official NSE daily bhavcopy archives**, **four zero-look-ahead VaR & Expected Shortfall models**, regulatory and statistical backtests, historical crises, hypothetical and custom stress scenarios, **Portfolio A vs. B comparisons**, and downloadable **branded PDF, interactive HTML, CSV, and 14-CSV ZIP reports**.

On branch **`feat/v2-vercel`**, RiskLens runs as a **Next.js 15 + FastAPI + Neon Postgres** web platform deployed on Vercel (`bom1`, Mumbai), while preserving the original **v1 Streamlit + CLI** quantitative engine (`main` branch and `app.py`) unchanged.

![RiskLens v2 Overview Dashboard](docs/images/v2_overview.png)

> Educational portfolio project. It is **not** investment advice, does **not** use real-time market feeds, and risk estimates are **not** guaranteed bounds on future losses.

---

## v2 Web Platform Highlights (`feat/v2-vercel`)

- **Flexible Portfolio Builder (`1–150` holdings, dual input modes):**
  - **`% Percentage` Mode** (weights summing to `100%` within rounding tolerance, editable total value) and **`₹ Amount-Wise` Mode** (enter rupee capital invested per security; weights and total investment update automatically).
  - Supports **single-stock portfolios** through large multi-asset portfolios (capped at **`150` holdings** per request as a serverless memory/timeout guard — not claimed as mathematically unlimited).
  - Searchable **`3,036` NSE symbol master**, duplicate blocking, pending-edit amber banners, disabled `Analyse Portfolio` button when invalid, and automatic retention of the last valid portfolio on error.
  - **Capital-allocation disclosure:** Amount mode represents *capital allocation weights* rebalanced daily, not verified share lots or realised personal returns.
- **Verified Market Data & Auditable Extreme-Move Registry:**
  - Core snapshot **`v_20261224_0d7a539e`** (`01 Jan 2018 – 24 Dec 2026`, `2,226` trading days, `62` logged cleaning entries) stored in **Neon Postgres** alongside **`54` pre-seeded custom assets** (**`59` total instant-load NSE assets**).
  - Distinguishes **verified genuine market crises**, **confirmed corporate-action discrepancies**, and **unreviewed large moves**. Three `BANDHANBNK` tail moves (`01 Oct 2018` `−20.00%`, `23 Mar 2020` `−25.02%`, `26 Mar 2020` `+39.32%`) are independently verified against official NSE bhavcopies and retained in `reference/verified_extreme_moves.csv` + Neon `verified_extreme_moves` rather than silently capped or blocked.
  - Unverified moves (e.g., unreviewed COVID-19 crashes) and Yahoo/NSE corporate-action disagreements remain **blocked** instead of fabricating or guessing prices.
- **Decision Tools & Analytics (`7` Interactive Tabs):**
  - **Overview:** 8 KPI cards (Total Investment, Ann. Return, Ann. Volatility, Max Drawdown, 99%/95% VaR & ES in `%` and `₹`, Largest Risk Driver, HHI Concentration Risk), Top-10 + `Others` allocation donut, and Growth of ₹100.
  - **Performance:** **`NIFTYBEES.NS` dividend-adjusted ETF proxy** benchmark (*beta, tracking error, excess return, information ratio* — explicitly **not** labelled official Nifty 50 TRI), asset-class breakdown, rule-based risk takeaways, correlation matrix, risk contributions, and **daily rebalancing vs. buy-and-hold** with `0–50 bps` one-way trading-cost slider.
  - **VaR & ES:** **Historical Simulation**, **Parametric Normal**, **EWMA Normal** (`λ = 0.94`), and **Filtered Historical Simulation (`FHS`)** at `95%` & `99%` confidence and `252d` / `500d` windows (strictly zero look-ahead).
  - **Stress Tests:** 7 historical crises (including single-stock safe display), hypothetical multi-asset shocks, volatility-regime correlation breakdown, and a **Custom Stress Shock Builder** (`Equity / Gold / Cash-Liquid / Custom`) with CSV export.
  - **Compare A vs B:** Side-by-side comparison on identical dates, value, and risk-free rate with quick presets (*Equal weight*, *Original 5*, *Add 20% Gold ETF*, *Trim top -10 pp*), deltas, overlaid growth curves, and CSV export.
  - **Backtesting:** Kupiec POF LR, **exact binomial coverage**, Christoffersen independence & conditional coverage, **Basel 250-day 99% Traffic Light** (`3.00x–4.00x`), and **Acerbi–Szekely `Z1`/`Z2` Expected Shortfall tests** — custom portfolios **never** reuse the baseline 5-asset backtest.
  - **Method & Reports:** Audit tables (data snapshot, verified extreme moves, cleaning log), disclosures, and downloads for **Branded PDF Risk Report** (`fpdf2`, pure Python), **Interactive HTML Report** (chunked stream `>4.5 MB`), **Summary CSV**, and **14-CSV Full Analytics ZIP Bundle**.

![RiskLens v2 Stress Tests in Amount-Wise Mode](docs/images/v2_stress.png)

---

## Key Verified Findings (`01 Jan 2018 – 24 Dec 2026`)

Equal-weight demonstration portfolio (`20%` each: HDFC Bank, TCS, Reliance Industries, Sun Pharma, Nippon India Gold ETF; `₹10,00,000`; `2,226` clean trading days, `2,225` daily returns):

- **Performance & diversification:** Total return **251.1%** (**15.3%** annualised), volatility **14.2%**, max drawdown **−28.0%** (`17 Jan` → `23 Mar 2020`), Sharpe **0.63** / Sortino **0.90** / Calmar **0.55** at `rf = 6.50%`. Reliance contributes **27.9%** of portfolio risk with 20% of capital; Gold ETF contributes **5.8%**.
- **Rebalancing vs. buy-and-hold:** Daily rebalancing earned **251.1%** (`112.1%` one-way annual turnover; **247.6%** at 10 bps cost) vs. **206.8%** buy-and-hold.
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

---

## Architecture

### v2 Deployment (`vercel.json`, region `bom1` Mumbai)

```text
Browser ──► Next.js 15 App Router (apps/web, React 19, TypeScript, Tailwind v4, Recharts)
               │  /api/v1/* rewrite (private binding)
               ▼
            FastAPI Stateless Service (backend/main.py, Python 3.12, fpdf2, yfinance)
               │  reuses pure quantitative engine (risklens/*) — zero formula duplication
               ▼
            Neon Postgres (risklens-db, sin1 Singapore)
               └─ clean_prices, symbols (3,036), symbol_changes (577), verified_closes,
                  verified_extreme_moves, custom_asset_cache (54), baseline_backtest, computed_cache
```

### API Endpoints (`backend/main.py`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service health check |
| `GET` | `/api/v1/data/status` | Active snapshot version, dates, bounds (`1–150`), defaults |
| `GET` | `/api/v1/data/cleaning-log` | Stage 1b/auto data-repair audit log |
| `GET` | `/api/v1/data/verified-extreme-moves` | Audited tail-event registry (`BANDHANBNK`, etc.) |
| `GET` | `/api/v1/symbols` | Search `3,036` NSE equities & ETFs by ticker/name |
| `POST` | `/api/v1/portfolio/analyse` | Full `%` or `₹` portfolio analytics, VaR/ES, crises, benchmark |
| `POST` | `/api/v1/portfolio/compare` | Side-by-side Portfolio A vs. Portfolio B comparison |
| `POST` | `/api/v1/portfolio/compare/export` | CSV download for A vs. B comparison |
| `POST` | `/api/v1/stress/custom` | Custom hypothetical shock builder (`%` & `₹`) |
| `POST` | `/api/v1/portfolio/backtest` | Isolated backtest (baseline served only for original 5-asset portfolio) |
| `POST` | `/api/v1/portfolio/export` | `pdf` (`fpdf2`), `html` (streamed), `csv`, or `zip` (14 CSVs) |

### Repository Map

| Path | Responsibility |
| --- | --- |
| `apps/web/` | Next.js 15 frontend (`Sidebar`, `OverviewTab`, `PerformanceTab`, `VarEsTab`, `StressTab`, `CompareTab`, `BacktestTab`, `MethodTab`, `RiskLensApp`) |
| `backend/` | FastAPI app (`main.py`), Neon Postgres access (`db.py`, `schema.sql`), idempotent seeder (`seed_db.py`), serializers (`serializers.py`) |
| `risklens/` | Pure quantitative Python engine — data validation/cleaning, `analytics.py`, `risk_models.py`, `backtesting.py`, `stress.py`, `decision_tools.py`, `pdf_report.py`, `dashboard.py`, `outputs.py`, HTML/ZIP report generators |
| `app.py` | Preserved v1 Streamlit dashboard UI (zero financial formulas) |
| `run_stage1.py` – `run_stage4.py` | CLI pipeline scripts (data, analytics, VaR/ES, backtesting & stress) |
| `reference/` | Audited Stage 1b NSE closes, symbol list (`3,036`), symbol changes (`577`), `verified_extreme_moves.csv` |
| `tests/` | Offline automated test suite (`322` tests across Stage 1–5, Amount-Wise `1..150`, verified extreme moves, A vs. B, custom stress, and PDF export) |
| `docs/` | Methodologies, [data investigation](docs/data_investigation.md), [case study](docs/case_study.md), [interview Q&A](docs/interview_qa.md), [CV bullets](docs/cv_bullets.md), [safe saving](docs/safe_saving.md), and screenshots |
| `.github/workflows/tests.yml` | CI running Python `pytest` (`main`, `master`, `feat/v2-vercel`, PRs) + Node 22 `tsc --noEmit` & `next build` |

---

## Local Development & Quick Start

### 1. Python Backend & v1 Streamlit / CLI (`Python 3.11+`)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1            # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt

# v1 CLI pipeline & Streamlit dashboard
python run_stage1.py --update-symbols # optional: refresh NSE symbol & change lists
python run_stage1.py                  # download & NSE-verify real data through latest session
python run_stage4.py                  # generate baseline backtest & stress outputs
python -m streamlit run app.py        # http://localhost:8501
```

### 2. v2 Full-Stack (`FastAPI + Next.js 15 + Neon Postgres`)

Requires `DATABASE_URL` / `DATABASE_URL_UNPOOLED` in `.env.local` (never committed):

```powershell
# Backend (port 8000)
python -m pip install -r backend/requirements.txt
python -m backend.seed_db
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (port 3000, separate terminal)
cd apps/web
npm ci
npm run dev
```

### 3. Automated Testing

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q

cd apps/web
npx tsc --noEmit
npm run build
```

All tests run offline using hand-calculated fixtures, published statistical tables (Kupiec 1995), mock DB/API fixtures, and simulated failure injection (no network calls or fabricated data inside production code).

---

## Data Sources, Licensing & Limitations

- **Access & licensing:** Historical adjusted closes originate from Yahoo Finance via `yfinance` and are **not committed to this repository**. Official daily bhavcopies and symbol lists come from NSE's public archive. **Vercel Authentication stays ON** on the hosted deployment until an authorized market-data API is wired into `risklens/data_provider.py` (`RISKLENS_DATA_PROVIDER`).
- **Known limitations:**
  - Not real-time data; analysis reflects the active snapshot (`v_20261224_0d7a539e`, through `24 Dec 2026`).
  - `NIFTYBEES.NS` is used as a dividend-adjusted **ETF proxy**, not official Nifty 50 TRI.
  - `nse_symbols.csv` has no authoritative sector column yet (sector attribution is intentionally omitted rather than guessed).
  - Selection/survivorship bias on user-chosen portfolios; thin 99% Historical tails (`252d` ≈ `2–3` days); custom assets get targeted NSE checks rather than every-date audits (demergers `< 20%` are undetected); Reliance's `20 Jul 2023` Jio Financial demerger adjustment is ~1.5 pp off on Yahoo.
  - Unverified large moves (e.g., `AXISBANK`, `BAJFINANCE`, `BAJAJFINSV`, `INDUSINDBK`, `ADANIPORTS`) and Yahoo/NSE disagreements (`TRENT`, `ADANIENT`) are deliberately blocked until audited.
  - Liquidity, price limits, intraday losses, and exact share-lot corporate actions are not modelled; Acerbi–Szekely `Ref 5%` uses a Gaussian benchmark rather than an exact distribution-free p-value.
- **v1 Streamlit screenshot:** preserved at [`docs/images/dashboard.png`](docs/images/dashboard.png).

**Built by Japneet Singh Bhalla** · MIT License
