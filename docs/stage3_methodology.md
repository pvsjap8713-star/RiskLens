# Stage 3 methodology: Value at Risk and Expected Shortfall

## What the numbers mean

- **99% one-day VaR:** the loss the model expects to be exceeded on 1% of trading days. It is not the largest
  possible loss, and it says nothing about how bad the exceptions are.
- **99% one-day ES:** the average loss on days at least as bad as VaR.
- **Sign:** VaR and ES are positive for a loss. Returns stay signed, so VaR 2% matches a return of -2%.
  A negative VaR would mean that the model expects a gain even on a bad day.
- **Rupees:** percentage loss x a hypothetical INR 10,00,000. Change `PORTFOLIO_VALUE_INR` in `config.py`.

99% is the headline level. 95% is shown beside it because it rests on five times as many tail days.

## The three models

| Model | Volatility estimate | Distribution | VaR | ES |
| --- | --- | --- | --- | --- |
| Historical | None | None: past returns as they are | -Q | -average of returns at or below Q |
| Normal | Equal weights, sample formula (n - 1) | Normal, with the window's mean | z s - m | s d(z) / p - m |
| EWMA | Recent days weigh more, decay 0.94 | Normal, with mean zero | z s | s d(z) / p |

p = 1 - confidence, z = normal quantile (2.326 at 99%, 1.645 at 95%), d = normal density, Q = p-quantile of the
window's returns, m = mean, s = volatility.

Volatility and distribution are separate choices. EWMA improves the volatility estimate, but it still assumes
a normal distribution. "Historical ES" and "Parametric ES" are therefore different methods: the first averages
actual bad days, the second is a formula driven by volatility.

These conventions match the research paper: mean-adjusted normal VaR, zero-mean EWMA started from the sample
variance of the first window, and ES at the same confidence level as VaR.

## Quantile convention for Historical VaR

Sort the n returns of the window from worst to best. With tail probability p, the quantile sits at position
(n - 1) x p, counting the worst return as position 0. If the position falls between two returns, RiskLens
interpolates in a straight line. This is Excel's `PERCENTILE.INC` and NumPy's `linear` method.

Example: the 252 days to 30 Nov 2026 at 99%. The position is 251 x 0.01 = 2.51. The 3rd and 4th worst returns
are -2.229% and -1.943%, so the quantile is -2.229 + 0.51 x 0.286 = -2.083%, and VaR is 2.08%.

## Tail-averaging convention for Historical ES

ES is the simple average of every return at or below the interpolated quantile, with the sign reversed. Each of
those days has equal weight, and returns tied with the quantile are included.

Without ties, the number of days averaged is the whole part of (n - 1) x p, plus 1:

| Window | Confidence | n x p (nominal tail) | Position | Days averaged | Share of the window |
| --- | --- | --- | --- | --- | --- |
| 252 | 99% | 2.52 | 2.51 | 3 | 1.19% |
| 252 | 95% | 12.60 | 12.55 | 13 | 5.16% |
| 500 | 99% | 5.00 | 4.99 | 5 | 1.00% |
| 500 | 95% | 25.00 | 24.95 | 25 | 5.00% |

Example: the three worst returns of the 252 days are -3.501%, -2.999% and -2.229%. Their average gives ES 2.91%.

### Limitations with small tail samples

1. **The tail is not exactly 1%.** Three of 252 days is 1.19% of the window, so 99% ES also averages in a milder
   day than a strict 1% tail would. A strict version gives the third day a weight of only 0.52:
   (3.501 + 2.999 + 0.52 x 2.229) / 2.52 = 3.04%. The simple average is therefore 0.13 points lower here.
2. **The convention itself moves the answer.** On the same returns:

   | Window, confidence | VaR: nearest worse / interpolated / nearest better | ES: simple average / strict tail |
   | --- | --- | --- |
   | 252 days, 99% | 2.23% / **2.08%** / 1.94% | **2.91%** / 3.04% |
   | 252 days, 95% | 1.53% / **1.52%** / 1.51% | **1.98%** / 1.99% |
   | 500 days, 99% | 1.98% / **1.94%** / 1.94% | **2.60%** / 2.60% |
   | 500 days, 95% | 1.35% / **1.34%** / 1.33% | **1.76%** / 1.76% |

   Bold is what RiskLens reports. The gap is largest where the tail holds the fewest days.
3. **One day dominates.** The single worst day carries a third of the weight in 252-day 99% ES. Averaging only
   the other two days would give 2.61% instead of 2.91%.
4. **It cannot go beyond history.** ES can never exceed the worst loss in the window, so a window without a crisis
   gives a reassuring number for the wrong reason.
5. **It moves in steps.** ES changes abruptly when one of a handful of days enters or leaves the window.
6. **VaR and ES are linked.** ES uses the estimated quantile as its cut-off, so an error in VaR carries into ES.

For these reasons, 99% Historical ES should be read with its bootstrap range, the 500-day figure and the
95% figure, never alone. The simple average is kept because it is transparent, easy to check in Excel and the
same as equation (11) of the research paper.

The Normal and EWMA models avoid the counting problem because their ES is a formula. They replace it with a
different weakness: the assumption that the tail has a normal shape.

Figures in this section were calculated on the data of 26 Dec 2026.

## Windows and look-ahead bias

- The estimate for day t uses the returns of days t-252 to t-1 (or t-500 to t-1), never day t itself.
- Tests change one day's return and confirm that no estimate up to and including that day moves.
- Windows are compared only on dates for which both exist.
- For EWMA the window sets only the starting variance. Its effect fades by 6% a day, so 252 and 500 days soon
  give the same answer. This is expected, not an error.
- The weights are today's 20% each applied to past returns, so this is the past risk of today's portfolio.

## Why 99% from 252 observations is weak

1. Only about 2.5 days are expected beyond 99% VaR. ES is an average of three days.
2. One extra bad day can move the estimate a lot. The report shows this with a bootstrap: the window is
   resampled 5,000 times, and the middle 90% of the results is reported.
3. The bootstrap treats days as independent and cannot produce a loss worse than the worst day in the window.
   True uncertainty is probably larger.
4. Historical VaR jumps when a large loss enters the window and drops when it leaves, a year or two later,
   although nothing happened in the market that day.
5. 500 days double the number of tail days but react more slowly and keep old conditions longer.

## Distribution assumptions

- Normal and EWMA assume a normal distribution. The report shows skewness and excess kurtosis (0 for a normal
  distribution). Fat tails matter more at 99% than at 95%, and more for ES than for VaR.
- Historical Simulation assumes that the window represents tomorrow and gives every past day equal weight.
- All models look backwards and ignore liquidity, intraday losses and trading costs.

## Not done here

No exceptions are counted and no model is called accurate. Exception counts and the Kupiec test are Stage 4.

## Safe saving of results

See `docs/safe_saving.md`.
