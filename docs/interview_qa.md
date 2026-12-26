# RiskLens — FRM & Quantitative Risk Analyst Interview Q&A

Concise, technically accurate answers anchored in RiskLens's exact verified results (`01 Jan 2018 – 24 Dec 2026`).

---

### 1. Why did EWMA Normal perform *worse* than equally weighted Normal at 99% VaR (`36` vs. `28` exceptions)?
EWMA (`λ = 0.94`) reacts faster to volatility changes: it raises VaR quickly during crashes, **lowering tail severity given an exception** (Acerbi–Szekely `Z1` improved from `−0.40` to `−0.13`). However, during calm stretches EWMA shrinks volatility tightly; when an abrupt fat-tailed shock arrives (portfolio excess kurtosis is **`13.70`**), a Gaussian `z = 2.326` multiplier is too narrow, causing *more* breaches (`36` vs. `28`, `17.2` expected).

### 2. Why did Filtered Historical Simulation (`FHS`) fix both issues?
FHS separates volatility dynamics from tail shape. It standardises each past return by its **own causal EWMA volatility** (`z_s = r_s / σ_s`, using data strictly before day `s`), then rescales those empirical shocks to tomorrow's EWMA volatility `σ_t`. That keeps EWMA's fast regime response *without* imposing Gaussian tails — cutting 99% exceptions to **`19` (252d)**, Basel 250d to **`3` (Green)**, and Acerbi–Szekely `Z2` to **`−0.24` (252d) / `−0.14` (500d)**.

### 3. Why did EWMA 252-day (`36` exceptions) differ from EWMA 500-day (`34` exceptions) if `λ = 0.94` forgets the seed?
On the original Nov 2026 audit, the two paths differed on **only two dates** (`20 Jan 2020` and `31 Jan 2020`) — right after the common backtest period began on `15 Jan 2020` (day 500). At day 500, the 500-day EWMA was freshly seeded with the 500-day sample variance (`~0.415%` higher VaR on day 0), while the 252-day EWMA had already decayed its seed over 248 days. After 60 trading days, their difference shrank below `0.002%`.

### 4. How did you prevent look-ahead bias across the pipeline?
- **Returns:** Day `t` uses only `P_{t-1}` and `P_t` with pre-fixed weights.
- **Rolling VaR/ES:** Forecast for day `t` slices `values[day - size : day]` (stops *before* `t`).
- **Causal FHS:** Historical return `r_s` is standardised only by `σ_s` computed from returns strictly before `s`.
- **Tests:** Automated tests shock `r_t` to `−25%` / `−30%` / `−40%` and assert every forecast up to and including day `t` is bit-for-bit unchanged. *(Caveat disclosed: choosing the 5 assets today still introduces hindsight/selection bias.)*

### 5. What is the difference between `PERCENTILE.INC` Historical VaR and exact probability-weighted ES?
At `n = 252`, `p = 0.01`, linear interpolation places the quantile at `(252 − 1) × 0.01 = 2.51`. RiskLens averages all returns at or below that quantile — **3 days** (`1.19%` of the window, not `1.00%`). A strict `1%` tail weights the 3rd worst day by `0.52` instead of `1.00` (giving ~`0.13 pp` higher ES on the Nov 2026 sample). RiskLens keeps the simple average for transparency and Excel parity, and displays the 500d window plus bootstrap 90% CI beside it.

### 6. Why isn't "not rejected" proof that a model is accurate?
Because statistical power in small samples is low. At `n = 250`, `p = 0.01`, Kupiec's exact binomial power to catch a model whose **true** exception rate is **double** the promise (`2%` instead of `1%`) is only **`~24%`**. Failing to reject simply means the sample lacks enough evidence to reject at `α = 5%`.

### 7. What chi-square quirk exists in Kupiec testing at `n = 250, p = 0.01`?
The χ²(1) LR approximation rejects **`0` exceptions** (`LR = 5.02 > 3.841`), even though observing `0` exceptions under a *perfectly calibrated* 99% model happens **`0.99^250 = 8.1%`** of the time (two-sided exact binomial `p = 18.9%`). That's why RiskLens reports **Exact binomial `p`** right alongside Kupiec LR.

### 8. Explain Acerbi–Szekely `Z1` vs. `Z2` for Expected Shortfall backtesting.
In positive-loss convention (`L_t > 0`, `ES_t > 0`):
- **`Z1 = 1 − mean(L_t / ES_t | L_t > VaR_t)`** tests **severity only**, ignoring how often breaches happened.
- **`Z2 = 1 − sum(L_t · I_t / ES_t) / (N · p)`** tests **count and severity jointly** (zero under calibration, negative when understating risk).
Notice on `EWMA 99% 252d`, `Z1` looks mild (`−0.13`) because breaches were moderately sized (`1.13× ES`), yet `Z2 = −1.35` exposes massive under-coverage (`36` breaches vs `17.2` expected)!

### 9. Explain the Basel Traffic Light zones.
For regulatory 99% 1-day VaR over the **latest 250 trading days**: `0–4` exceptions = **Green** (`3.00×` multiplier), `5–9` = **Yellow** (`3.40×`–`3.85×`), `10+` = **Red** (`4.00×`). On `22 Dec 2025 – 24 Dec 2026`: **FHS (`3`)** and **Historical (`4`, upper edge)** are **Green**, while **EWMA (`5`)** and **Normal (`6`)** are **Yellow**.

### 10. Why did you see `Independence p (simulated) = 1.000` for EWMA 99%?
With `36` exceptions in `1,725` days, expected consecutive pairs under independence are `36×35 / 1725 ≈ 0.73`. Observing `n11 = 1` is almost at the expectation (`LR ≈ 0.07`), whereas `n11 = 0` yields a larger LR! Since a two-sided LR test sums permutations with `LR_sim ≥ LR_obs`, almost every random shuffle meets or exceeds `LR_obs`, giving `p ≈ 1.000`.

### 11. How does your ratio-repair formula keep dividend-adjusted prices coherent?
Instead of pasting raw unadjusted NSE prices into a dividend/split-adjusted Yahoo series, RiskLens computes `clean_price[t] = clean_price[t−1] × (NSE_close[t] / NSE_prev_close[t])`. On normal dates without corporate actions, the ratio cancels out dividend/split scaling factors; on split/dividend dates in `custom_data.py`, it explicitly adjusts `NSE_close × split / (NSE_prev_close − dividend)`.

### 12. Why did `GOLDBEES` need repairs both historically and live?
Historically, Yahoo divided `GOLDBEES` by 100 twice around its Dec 2019 unit split (NSE circular `NSE/CML/42873`). Live in Dec 2026, Yahoo returned `NaN` for `GOLDBEES.NS` on `18 Dec` & `21 Dec 2026`. RiskLens's `auto_verify_with_nse()` fetched official bhavcopies and repaired both automatically (`−0.63%`, `+0.01%`), while leaving `> 20%` moves unresolved for human review.

### 13. Why is Reliance's risk share (`27.9%`) larger than its capital weight (`20%`)?
Marginal risk contribution is `(C w)_i / σ_p`. Reliance has both the **highest standalone volatility (`27.6%`)** and the **highest average correlation** with the other three equities (`0.40` with HDFC Bank, `0.29` with TCS, `0.26` with Sun Pharma). Gold ETF (`16.8%` vol, `~0.00` correlation to equities) acts as a diversifier and brings only **`5.8%`** of portfolio risk.

### 14. Why did daily rebalancing outperform buy-and-hold (`251.1%` vs. `206.8%`)?
Mean-reverting / imperfectly correlated assets (especially Gold ETF vs. equities) let daily rebalancing trim winners and buy laggards (**volatility harvesting**), with `112%` one-way annual turnover. Real costs reduce the edge (`247.6%` at 10 bps cost), and in strongly trending markets buy-and-hold can outperform — it is a sample feature, not a guaranteed rule.

### 15. Can you deploy this live on Yahoo Finance for public users?
No. Yahoo Finance via `yfinance` is for personal/educational use, not commercial redistribution or hosted multi-user scraping. That is why RiskLens isolates data fetching behind `MarketDataProvider` (`RISKLENS_DATA_PROVIDER`) so a licensed API (e.g., EODHD, Twelve Data, or authorised NSE feed) can be plugged in before any public launch.
