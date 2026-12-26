# Stage 2 methodology

## Data gate

Stage 2 reads only `data/clean/adjusted_close_clean.csv`. Stage 1 saves a record beside it with the settings
and file fingerprints it used. Stage 2 stops if the clean file is missing, was edited, or no longer matches
the tickers, dates, raw data or verified NSE closes.

## Formulas

| Measure | Formula |
| --- | --- |
| Asset return | R_t = P_t / P_(t-1) - 1 |
| Portfolio return | sum of w_i x R_i,t |
| Annualised return | (1 + total return)^(252 / days) - 1 |
| Annualised volatility | daily sample standard deviation x sqrt(252) |
| Annualised covariance | daily sample covariance x 252 |
| Drawdown | value / highest value so far - 1 |
| Risk contribution | w_i x (C w)_i / portfolio volatility |

Sample formulas divide by n - 1. Returns and drawdowns keep their sign, so losses are negative.
Stage 3 will report VaR as a positive loss and will state that change of sign.

## Daily rebalancing

The portfolio return formula is exact only if weights are restored at every close. Assets that rise are
trimmed and assets that fall are topped up, at the closing price and at no cost.

This choice matters. On the data of 26 Dec 2026, with 20% in each asset:

| | Total return | Annualised return |
| --- | --- | --- |
| Daily rebalancing, no costs (used here) | 257.9% | 15.7% |
| Buy and hold, no costs | 211.2% | 13.8% |

Rebalancing traded about 1.1 times the portfolio's value a year (one way). Real costs would reduce the
first row. The gap is a feature of this sample, not a general rule.

## Look-ahead bias

- The return on day t uses only the prices of days t-1 and t, and weights fixed beforehand.
- Drawdown compares each day with the highest value up to that day, never a later one.
- A test changes the last day's prices and confirms that every earlier result is unchanged.
- Volatility, correlation and risk contributions use the whole period. They describe the past and must not
  be used as if they had been known earlier. Stage 4 forecasts will use rolling windows.
- Not removed: the assets were selected with hindsight (selection bias).

## Other limitations

- 252 days is a convention. This data has 247.7 sessions a year; on calendar time the annualised return is 15.4%.
- Some NSE weekend sessions are short but count as full days.
- Correlation measures only linear links, averaged over nine years. It can rise sharply in a crisis.
- Volatility says little about extreme losses.
- Yahoo's return for Reliance on 20 Jul 2023 is about 1.5 percentage points too low, or about 0.3 points
  for this portfolio on that one day.
