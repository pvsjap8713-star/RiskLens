# Stage 5: dashboard and custom portfolios

## Structure

| File | Role |
| --- | --- |
| `app.py` | Page layout only |
| `risklens/dashboard.py` | Allocation rules, live calculations, own backtest, loading the saved baseline |
| `risklens/custom_data.py` | Download and checks for newly added assets |
| `risklens/nse_data.py` | NSE symbols, former symbols and official daily files |
| `risklens/dashboard_report.py` | Downloadable report and figures |

The dashboard calls the functions of Stages 2 to 4. It has no formulas of its own.

## Data rules for custom portfolios

The five original assets use the clean Stage 1b prices, which were compared with NSE on every date. The repairs made
for them are **never copied** to other assets. A new asset is checked like this:

| Check | Result |
| --- | --- |
| Row on a day when NSE was closed | Removed and logged |
| Missing price | Filled only from the asset's own official NSE close, otherwise **blocked** |
| 18 Mar 2025 and 2 May 2025, when Yahoo was wrong for all five original assets | Compared with the asset's own NSE close, corrected if different |
| One-day move above 20% that NSE contradicts (for example a split applied twice) | Repaired from NSE, if Yahoo and NSE agree again within five days, otherwise **blocked** |
| One-day move above 20% that NSE confirms | **Blocked until the user reviews it**, because it may be a demerger |
| Zero, negative or infinite price; more than 25 gaps; prices that stop early; NSE unreachable when it is needed | **Blocked** |
| Fewer than 750 common daily returns | **Blocked**. The 500-day window needs history, and a backtest needs about a year more |

A repaired price = previous price x (NSE close x split / (NSE previous close - dividend)). Symbols that changed are
followed back in time (ETERNAL was ZOMATO). Every change is listed on the "Method and reports" page.

When a portfolio is refused, the page keeps showing the previous one.

### Test of these checks

On 26 Dec 2026 the five original assets were passed through the same checks **as if they were new**. The daily returns
matched the fully verified data, except for four of about 11,000 (largest difference 0.45 percentage points).

### What the checks cannot find

- Small Yahoo errors on other dates. New assets are not compared with NSE on every date.
- Demergers, rights issues and similar events that move the price by less than 20%.
- Whether a confirmed large move was a real loss. Only the user can decide that.

## Historical results, estimates and hypothetical results

- **Historical**: how the chosen weights would have performed. Grey label.
- **Model estimate**: next-day VaR and ES, from returns up to the last date only. Blue label.
- **Hypothetical**: invented shocks without a probability. Orange label.

The original five assets keep their Stage 4 scenarios. Any other selection gets general shocks by asset class (equity,
precious metal, debt or cash). ETF classes come from the NSE list; unusual ETFs may not fit their class well.

## Backtests

- **This portfolio**: calculated on request from the portfolio's own one-day-ahead forecasts. The forecasts never use
  later returns, but the portfolio itself was chosen knowing the past. Changing a portfolio until a model is no longer
  rejected makes the test meaningless.
- **Original portfolio (saved baseline)**: read from Stage 4 and always labelled. It is refused if its files were
  edited or if weights, dates, data or model settings changed since it was saved.

## Limits of this version

- Two to seven assets, long only, NSE stocks and ETFs.
- The analysis period is fixed in `config.py` and ends on 30 Nov 2026.
- The symbol list was downloaded from NSE on 26 Dec 2026. Newer listings are missing, but they would not have enough
  history yet.
- Yahoo Finance data is for personal use. Do not publish the downloaded prices.
