# RiskLens Case Study: Turning Market-Risk Theory into a Verified Python Platform

**Author:** Japneet Singh Bhalla (B.Sc. Finance, NMIMS Navi Mumbai)  
**Domain:** Equity/ETF Market Risk · VaR & Expected Shortfall · Statistical Backtesting · Financial Data Engineering

---

## 1. Problem Statement
Individual investors and junior analysts routinely track portfolio *returns* while struggling to quantify:
1. How much **market risk** they hold and which asset actually drives it (capital share vs. risk share).
2. Whether classic **normal-distribution VaR models** fail during fat-tailed Indian equity episodes.
3. Whether **raw free market data** (`yfinance`) can be trusted without exchange-level validation.
4. How a portfolio behaves during historical crises vs. hypothetical shocks — without confusing the two.

## 2. Solution & Engineering Design
RiskLens separates **pure quantitative logic** (`risklens/analytics.py`, `risk_models.py`, `backtesting.py`, `stress.py`) from **data engineering** (`data_provider.py`, `cleaning.py`, `nse_data.py`, `custom_data.py`, `outputs.py`) and **presentation** (`app.py`, Plotly charts, offline HTML/ZIP reports):
- **Dynamic real-data pipeline:** Defaults to the latest completed NSE session (`--end` pins any historical date for reproducibility) behind a pluggable `MarketDataProvider` interface.
- **Official NSE verification:** Flags gaps, stale repeats, holidays, and `> 20%` moves; repairs verified discrepancies using ratio adjustment `prev_clean × (NSE_close / NSE_prev_close)` so adjusted dividend/split scales stay coherent.
- **Safety:** Atomic temp-folder swaps (`outputs.py`) with rollback on locked-file errors and SHA-256 tamper detection between Stage 1 and Stages 2–4.

## 3. Data-Quality Discoveries (Real Evidence)
Auditing `01 Jan 2018 – 24 Dec 2026` against official NSE bhavcopies uncovered **62 logged changes**:
- **Dec 2019 `GOLDBEES.NS` 100× double-split error** (Yahoo divided post-split prices by 100 twice, creating a fake −99% / +9,900% move).
- **False holiday row (`15 Jan 2026`)** and missing normal/weekend sessions (e.g. Budget Day `01 Feb 2020`, `01 Feb 2026`).
- **Live Dec 2026 gaps (`18 Dec` & `21 Dec 2026`)** where Yahoo returned `NaN` for `GOLDBEES.NS` — caught and repaired automatically from NSE bhavcopy archives.
- **Known limitation disclosed:** Reliance's `20 Jul 2023` Jio Financial demerger return on Yahoo is ~1.5 pp too low (`-0.12%` vs. `~+1.40%` implied).

## 4. Quantitative Results (`20%` Equal-Weight 5-Asset Portfolio, `01 Jan 2018 – 24 Dec 2026`)
- **Risk decomposition:** With `20%` capital each, **Reliance drove `27.9%`** of volatility while **Gold ETF drove only `5.8%`**.
- **Risk-adjusted performance (`rf = 6.50%`):** Return `15.3%` ann., vol `14.2%`, max DD `−28.0%`, Sharpe `0.63`, Sortino `0.90`, Calmar `0.55`. Daily rebalancing (`112%` one-way annual turnover) outperformed buy-and-hold (`251.1%` vs. `206.8%`, `247.6%` at 10 bps cost).
- **Model validation (`1,725` one-day-ahead forecasts, `15 Jan 2020 – 24 Dec 2026`, 99% VaR):**
  - Excess kurtosis of **`13.70`** breaks Gaussian tails: **Normal (`28`, `p=0.017`, `Z2=-1.28`, Basel Yellow `6`)** and **EWMA Normal (`36`, `p<0.001`, `Z2=-1.35`, Basel Yellow `5`)** both failed.
  - **Historical Simulation (`252d`)** passed Kupiec (`20`, `p=0.516`, Basel Green `4`) but stayed slightly below the ES `Z2` benchmark (`-0.46` vs. `-0.43`).
  - **Filtered Historical Simulation (`FHS`)** — combining causal EWMA vol scaling with empirical standardized shocks — achieved **`19` exceptions (`1.10%`, `p=0.677`)**, **Basel Green (`3` for 252d, `2` for 500d)**, and **passed ES diagnostics (`Z2 = -0.24` / `-0.14`, Mean `L/ES = 0.99x` on 500d)**.
- **Stress & regimes:** COVID-19 crash `2020`: `−27.2%` (`−INR 2,72,214`). On volatile days, daily volatility jumped `2.8×` and average pairwise correlation tripled (`0.12 → 0.36`).

## 5. Production Path Beyond MVP
Before serving external users publicly: swap `YahooFinanceProvider` for a licensed market-data API (e.g., EODHD / Twelve Data / authorised NSE feed) via `RISKLENS_DATA_PROVIDER`, add persistent database caching + monitoring, and consider a dedicated API backend if multi-user concurrency outgrows Streamlit.
