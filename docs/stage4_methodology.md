# Stage 4 methodology: backtesting and stress testing

# Part A: VaR backtesting

## Matching forecasts and losses

- Loss = -return, so losses are positive, like VaR.
- The forecast for day t uses returns up to the previous trading day and is compared only with the loss of day t.
  `aligned_forecasts.csv` shows both dates (`last_data_used` and `date`) for every forecast.
- An exception is a loss **greater than** the VaR forecast.
- All models and windows are tested on the same dates. The 500-day window needs the most history, so the
  comparison starts on 15 Jan 2020 and gives 1,707 forecasts per model.

## The three tests

| Test | Question | Statistic |
| --- | --- | --- |
| Kupiec (proportion of failures) | Is the exception rate equal to the promised rate? | LR_uc = 2 [ln L(observed rate) - ln L(promised rate)], chi-square, 1 degree of freedom |
| Christoffersen independence | Is an exception equally likely after a quiet day and after an exception? | LR_ind = 2 [ln L(two rates) - ln L(one rate)], chi-square, 1 degree of freedom |
| Conditional coverage | Both together | LR_cc = LR_uc + LR_ind, chi-square, 2 degrees of freedom |

LR_uc uses all days and LR_ind uses the steps between days, which is the usual practical convention.

## When the clustering tests are appropriate

The chi-square p-values are approximations for large samples. At 99% there are only one or two back-to-back
exceptions, so RiskLens also simulates each p-value 5,000 times:

- **Independence:** the same exceptions are shuffled into random order.
- **Conditional coverage:** days are drawn independently with exactly the promised rate.

Conclusions about clustering use the simulated values. If no exception has a following day, the result is
"not calculable" instead of a misleading number. The independence test sees only consecutive days, so
exceptions two or three days apart are missed.

## Reading the results

- A **rejection** is evidence that the model does not do what it promises.
- **"Not rejected" is not proof of accuracy.** The report shows how weak the test can be: with 250 forecasts at
  99%, a model with twice the promised exceptions is caught only about 24% of the time.
- VaR backtests ignore how large the exceptions are. Expected Shortfall is not backtested here.
- Twelve model versions share the same returns. They are not twelve independent experiments.

# Part B: stress testing

## Past crises

- The start date is the **last close before the fall**. Its own return is not included.
- Market crises run between closing levels of the Nifty 50, so they were not picked to suit this portfolio. The gold
  episode is the exception: it was chosen from this portfolio's own data, to show the diversifier failing.
- Today's weights are applied and restored at every close, as in Stage 2.
- Contribution of an asset = sum of (value at the previous close x weight x asset return). Contributions add up
  exactly to the portfolio result.

| Crisis | Period | Nifty 50 (closing levels, Yahoo Finance) |
| --- | --- | --- |
| IL&FS credit squeeze 2018 | 28 Aug to 26 Oct 2018 | -14.6% |
| COVID-19 crash 2020 | 14 Jan to 23 Mar 2020 | -38.4% |
| Ukraine war 2022 | 15 Feb to 7 Mar 2022 | -8.6% |
| Election result 2024 | 3 to 4 Jun 2024 | -5.9% |
| US tariffs 2025 | 2 to 7 Apr 2025 | -5.0% |
| Iran war and oil 2026 | 27 Feb to 30 Mar 2026 | -11.3% |

The names are labels for well-known episodes. They do not claim that one event caused the whole fall.

## Hypothetical shocks

The shocks in `config.py` (`HYPOTHETICAL_SHOCKS`) are **invented round numbers**. They answer "what if", not "how
likely". Contribution = weight x assumed price change. If you change the tickers, every shock must be updated.

## Normal and volatile days

A day is volatile if the portfolio volatility of the **previous 20 days** was more than one standard deviation
above its average. The day's own return is never used, so a day cannot be called volatile because it was bad.
The threshold uses the whole period and is therefore hindsight: suitable for description, not as a warning signal.

Correlations measured on volatile days are partly higher because large moves dominate them, so part of the increase
is statistical and not a change in how the assets behave.

## Limitations

- Weights and assets were chosen with hindsight.
- Costs, liquidity, price limits and trading halts are ignored.
- The worst day of a crisis is chosen because it was bad. Comparing it with VaR shows size, not failure rate.
- The Reliance demerger adjustment on 20 Jul 2023 is imperfect (see `data_investigation.md`). It is outside every
  crisis period.
