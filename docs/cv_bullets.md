# RiskLens — Draft CV Bullet Points (Truthful & Interview-Defensible)

Pick 3–4 bullets depending on the target role (Market Risk Analyst / Risk Analytics / Quant Trainee):

- **Built RiskLens**, an end-to-end Python/Streamlit market-risk platform for NSE equities & ETFs combining real Yahoo Finance adjusted closes with automated **official NSE bhavcopy verification**; detected and repaired **62 historical and live data anomalies** (including a 100× `GOLDBEES` double-split error and missing Dec 2026 ETF sessions).
- **Implemented 4 zero-look-ahead VaR & Expected Shortfall models** (Historical, Parametric Normal, EWMA `λ=0.94`, and causal **Filtered Historical Simulation**) across 95%/99% confidence and 252/500-day windows, plus risk contributions, Sharpe/Sortino/Calmar, and rebalancing-vs.-buy-and-hold turnover/cost analysis.
- **Validated risk models over 1,725 out-of-sample forecasts (`2020–2026`)** using Kupiec POF, exact binomial coverage, Christoffersen independence/CC (simulated p-values), **Basel 250-day traffic lights**, and **Acerbi–Szekely `Z1`/`Z2` ES backtests**; showed Normal (`28` breaches, Yellow `6`) and EWMA (`36`, Yellow `5`) failed 99% VaR due to fat tails (excess kurtosis `13.7`), while FHS achieved `19` breaches (Green `3`) and `Z2 = −0.24`.
- **Engineered production-style reliability** with atomic temp-folder file swaps & rollback, SHA-256 tamper-evident data gates, a pluggable `MarketDataProvider` interface for licensed APIs, and **299 automated offline `pytest` tests** (hand-checked math, published Kupiec 1995 benchmarks, failure injection, and GitHub Actions CI).

---

## Public Deployment & Data-Licensing Note
- Keep `data/` and `outputs/` excluded from GitHub (already enforced by `.gitignore`).
- Before hosting RiskLens publicly as a multi-user web app, register an **authorised market-data API adapter** in `risklens/data_provider.py` (`RISKLENS_DATA_PROVIDER`) rather than scraping Yahoo Finance from a shared server.
- Never claim real-time intraday feeds or investment advice; RiskLens operates on completed daily closes.
