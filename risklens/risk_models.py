"""One-day Value at Risk (VaR) and Expected Shortfall (ES).

CONVENTIONS
- VaR and ES are POSITIVE numbers for a loss (0.02 = a loss of 2%).
- Horizon: one trading day. Returns: simple daily portfolio returns.
- 99% VaR: the loss the model expects to be exceeded on 1% of days.
  It is not the largest possible loss.
- ES: the average loss on the days that are at least as bad as VaR.
- The estimate for day t uses returns up to day t-1 only.

Three separate choices make up each model:
  Historical : no volatility estimate, no distribution; uses past returns as they are
  Normal     : equally weighted volatility + normal distribution
  EWMA       : recent-weighted volatility  + normal distribution
  FHS        : Filtered Historical Simulation (EWMA vol scaling + empirical shocks)
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import norm

MODELS = ["Historical", "Normal", "EWMA", "FHS"]


def tail_probability(confidence: float) -> float:
    """0.99 -> 0.01. Rounded, because 1 - 0.99 is not exactly 0.01 in Python."""
    if not 0.5 < confidence < 1:
        raise ValueError("Confidence must be between 0.5 and 1, for example 0.99.")
    return round(1 - confidence, 10)


def historical_var_es(window: np.ndarray, confidence: float) -> tuple[float, float]:
    """VaR and ES read directly from past returns.

    Quantile convention: linear interpolation between the two nearest returns,
    the same as Excel's PERCENTILE.INC. ES averages every return at or below it.
    """
    quantile = np.quantile(window, tail_probability(confidence), method="linear")
    tail = window[window <= quantile + 1e-12]  # the tiny margin absorbs rounding error
    return float(-quantile), float(-tail.mean())


def normal_var_es(mean: float, volatility: float, confidence: float) -> tuple[float, float]:
    """VaR and ES if the next return is normal with this mean and volatility.

    VaR = z * volatility - mean
    ES  = density(z) / tail probability * volatility - mean
    """
    tail = tail_probability(confidence)
    z = norm.ppf(1 - tail)
    return float(z * volatility - mean), float(norm.pdf(z) / tail * volatility - mean)


def ewma_variances(returns: np.ndarray, seed_days: int, decay: float) -> np.ndarray:
    """Variance forecasts for day seed_days, seed_days + 1, ... and the next day.

    The first forecast is the sample variance of the first seed_days returns.
    Then: new variance = decay * old variance + (1 - decay) * latest return squared.
    The mean return is taken as zero, as in RiskMetrics.
    """
    if not 0 < decay < 1:
        raise ValueError("EWMA decay must be between 0 and 1.")
    forecasts = [returns[:seed_days].var(ddof=1)]
    for latest_return in returns[seed_days:]:
        forecasts.append(decay * forecasts[-1] + (1 - decay) * latest_return**2)
    return np.array(forecasts)


def causal_ewma_volatilities(returns: np.ndarray, decay: float) -> np.ndarray:
    """Strictly causal one-step EWMA volatility for each day (uses returns BEFORE that day only).

    Day 0 has no prior return (NaN). Day 1 uses r[0]^2; day t uses decay * v[t-1] + (1 - decay) * r[t-1]^2.
    """
    if not 0 < decay < 1:
        raise ValueError("EWMA decay must be between 0 and 1.")
    n = len(returns)
    variances = np.full(n, np.nan, dtype=float)
    if n > 1:
        variances[1] = returns[0] ** 2
        for day in range(2, n):
            variances[day] = decay * variances[day - 1] + (1 - decay) * returns[day - 1] ** 2
    return np.sqrt(np.maximum(variances, 0.0))


def fhs_var_es(
    window_returns: np.ndarray,
    window_vols: np.ndarray,
    next_vol: float,
    confidence: float,
) -> tuple[float, float]:
    """Filtered Historical Simulation (Hull & White, 1998): EWMA-scaled empirical shocks.

    Standardises each historical return by its own prior EWMA volatility, then rescales
    those empirical shocks to next_vol before applying Historical VaR and ES.
    """
    valid = np.isfinite(window_vols) & (window_vols > 0)
    if not valid.any() or not np.isfinite(next_vol) or next_vol <= 0:
        return historical_var_es(window_returns, confidence)
    shocks = window_returns[valid] / window_vols[valid]
    return historical_var_es(shocks * next_vol, confidence)


@dataclass
class RiskEstimates:
    rolling: pd.DataFrame  # one row per date, model, window and confidence
    latest: pd.DataFrame  # estimates for the next trading day, after the last return


def estimate_risk(
    returns: pd.Series,
    windows: tuple[int, ...],
    confidence_levels: tuple[float, ...],
    decay: float,
) -> RiskEstimates:
    """Estimate one-day-ahead VaR and ES for every model, window and day."""
    if not np.isfinite(returns).all():
        raise ValueError("Returns contain missing or infinite values.")
    if not returns.index.is_monotonic_increasing or returns.index.has_duplicates:
        raise ValueError("Returns must be in date order without repeated dates.")
    if len(returns) <= max(windows):
        raise ValueError(f"At least {max(windows) + 1} returns are needed, not {len(returns)}.")

    values = returns.to_numpy(dtype=float)
    causal_vols = causal_ewma_volatilities(values, decay)
    rows = []
    for size in windows:
        variances = ewma_variances(values, size, decay)
        for day in range(size, len(values) + 1):
            # values[day - size : day] stops BEFORE day, so there is no look-ahead.
            window = values[day - size : day]
            vol_window = causal_vols[day - size : day]
            next_ewma_vol = float(np.sqrt(variances[day - size]))
            # The final step has no return yet: it is the forecast for the next trading day.
            date = returns.index[day] if day < len(values) else pd.NaT
            mean, volatility = window.mean(), window.std(ddof=1)
            for confidence in confidence_levels:
                estimates = [
                    historical_var_es(window, confidence),
                    normal_var_es(mean, volatility, confidence),
                    normal_var_es(0.0, next_ewma_vol, confidence),
                    fhs_var_es(window, vol_window, next_ewma_vol, confidence),
                ]
                for model, (var, es) in zip(MODELS, estimates):
                    rows.append((date, model, size, confidence, var, es))

    table = pd.DataFrame(rows, columns=["date", "model", "window", "confidence", "var", "es"])
    is_latest = table["date"].isna()
    return RiskEstimates(
        rolling=table[~is_latest].reset_index(drop=True),
        latest=table[is_latest].drop(columns="date").reset_index(drop=True),
    )


def add_rupee_losses(table: pd.DataFrame, portfolio_value: float) -> pd.DataFrame:
    """Loss in rupees = portfolio value * loss in percent."""
    if portfolio_value <= 0:
        raise ValueError("Portfolio value must be positive.")
    return table.assign(var_inr=table["var"] * portfolio_value, es_inr=table["es"] * portfolio_value)


def compare_windows(rolling: pd.DataFrame) -> pd.DataFrame:
    """Summarise each window over the SAME dates, so the comparison is fair."""
    first_common = rolling.groupby("window")["date"].min().max()
    common = rolling[rolling["date"] >= first_common]
    return (
        common.groupby(["confidence", "model", "window"])
        .agg(average_var=("var", "mean"), lowest_var=("var", "min"), highest_var=("var", "max"),
             average_es=("es", "mean"), highest_es=("es", "max"), days=("var", "size"))
        .reset_index()
        .sort_values(["confidence", "model", "window"], ascending=[False, True, True], ignore_index=True)
    )


def sampling_uncertainty(
    returns: pd.Series,
    windows: tuple[int, ...],
    confidence_levels: tuple[float, ...],
    draws: int = 5000,
    seed: int = 2026,
) -> pd.DataFrame:
    """How far could Historical VaR and ES move just by chance?

    Bootstrap: redraw the window with replacement many times and re-estimate.
    The range holds the middle 90% of results. It treats days as independent,
    so with volatility clustering the true uncertainty is larger.
    """
    random = np.random.default_rng(seed)
    rows = []
    for size in windows:
        window = returns.to_numpy(dtype=float)[-size:]
        samples = random.choice(window, size=(draws, size), replace=True)
        for confidence in confidence_levels:
            var, es = historical_var_es(window, confidence)
            results = np.array([historical_var_es(sample, confidence) for sample in samples])
            low, high = np.quantile(results, [0.05, 0.95], axis=0)
            rows.append(
                {
                    "confidence": confidence, "window": size,
                    "expected_tail_days": size * tail_probability(confidence),
                    "days_in_es": int((window <= -var + 1e-12).sum()),
                    "var": var, "var_low": low[0], "var_high": high[0],
                    "es": es, "es_low": low[1], "es_high": high[1],
                }
            )
    return pd.DataFrame(rows).sort_values(["confidence", "window"], ascending=[False, True], ignore_index=True)


def distribution_shape(returns: pd.Series, windows: tuple[int, ...]) -> pd.DataFrame:
    """Compare past returns with a normal distribution (skewness 0, excess kurtosis 0)."""
    periods = {f"Latest {size} days": returns.iloc[-size:] for size in windows}
    periods[f"All {len(returns)} days"] = returns
    return pd.DataFrame(
        {
            name: {
                "mean": part.mean(), "volatility": part.std(ddof=1),
                "skewness": part.skew(), "excess_kurtosis": part.kurt(), "worst_day": part.min(),
            }
            for name, part in periods.items()
        }
    ).T.rename_axis("period").reset_index()
