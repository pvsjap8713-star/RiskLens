"""Stress tests: past crises, hypothetical shocks and volatile periods.

A stress test asks "how much would we lose IF this happened?". Unlike VaR, it
gives no probability. All results use today's weights.
"""

import numpy as np
import pandas as pd


def crisis_analysis(
    asset_returns: pd.DataFrame, weights: pd.Series, periods: dict[str, tuple[str, str, str]],
    first_price_date: pd.Timestamp,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replay each crisis with today's weights, restored at every close.

    Each day an asset gains or loses: portfolio value at the previous close x weight x return.
    Adding these amounts up gives contributions that sum exactly to the portfolio's result.
    """
    summary, contributions = [], {}
    for name, (start, end, reason) in periods.items():
        start_day, end_day = pd.Timestamp(start), pd.Timestamp(end)
        if start_day >= end_day:
            raise ValueError(f"Crisis '{name}': the start must be before the end.")
        if start_day < first_price_date or end_day > asset_returns.index[-1]:
            raise ValueError(f"Crisis '{name}' is outside the price data. Change CRISIS_PERIODS in config.py.")
        # The start date is the last close BEFORE the fall, so its own return is left out.
        part = asset_returns[(asset_returns.index > start_day) & (asset_returns.index <= end_day)]
        if part.empty:
            raise ValueError(f"Crisis '{name}' contains no trading days.")

        portfolio = part @ weights
        value = (1 + portfolio).cumprod()
        value_before = value.shift(1, fill_value=1.0)
        contributions[name] = (part * weights).mul(value_before, axis=0).sum()
        path = np.concatenate([[1.0], value.to_numpy()])
        summary.append({
            "crisis": name, "start": start_day, "end": end_day, "what_happened": reason, "trading_days": len(part),
            "portfolio_return": value.iloc[-1] - 1,
            "deepest_fall": (path / np.maximum.accumulate(path) - 1).min(),
            "worst_day_return": portfolio.min(), "worst_day": portfolio.idxmin(),
        })
    return pd.DataFrame(summary), pd.DataFrame(contributions).T.rename_axis("crisis")


def add_var_context(crises: pd.DataFrame, aligned: pd.DataFrame, window: int, confidence: float) -> pd.DataFrame:
    """Compare each crisis's worst day with the VaR that was forecast for that very day."""
    forecasts = aligned.query("model == 'Historical' and window == @window and confidence == @confidence")
    var = crises["worst_day"].map(forecasts.set_index("date")["var"])
    return crises.assign(var_forecast=var, loss_to_var=-crises["worst_day_return"] / var)


def hypothetical_losses(shocks: dict[str, dict[str, float]], weights: pd.Series) -> pd.DataFrame:
    """Contribution of each asset = weight x assumed price change. The Portfolio column is the total."""
    rows = {}
    for name, shock in shocks.items():
        if set(shock) != set(weights.index):
            raise ValueError(f"Shock '{name}' must cover exactly these tickers: {list(weights.index)}")
        changes = pd.Series(shock, dtype=float)[weights.index]
        if not np.isfinite(changes).all() or (changes < -1).any():
            raise ValueError(f"Shock '{name}': a price cannot fall by more than 100%.")
        rows[name] = weights * changes
    table = pd.DataFrame(rows).T.rename_axis("scenario")
    table["Portfolio"] = table.sum(axis=1)
    return table


def volatile_days(portfolio_returns: pd.Series, days: int) -> tuple[pd.Series, float]:
    """Mark days that FOLLOW a volatile spell. Returns (True/False per day, threshold).

    A day is judged only by the volatility of the days before it, never by its own return.
    The threshold (average + 1 standard deviation) uses the whole period, so it is known
    only with hindsight: good for describing the past, not for a live warning.
    """
    before = portfolio_returns.rolling(days).std().shift(1).dropna()
    threshold = float(before.mean() + before.std())
    return (before > threshold).rename("volatile"), threshold


def average_correlation(correlation: pd.DataFrame) -> float:
    """Average over all different pairs of assets (NaN when fewer than two assets)."""
    upper = np.triu_indices(len(correlation), k=1)
    if len(upper[0]) == 0:
        return float("nan")
    return float(correlation.to_numpy()[upper].mean())


def compare_regimes(returns: pd.DataFrame, volatile: pd.Series) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Describe normal and volatile days. returns has one column per asset plus Portfolio."""
    summary, correlations = [], {}
    for name, flag in [("Normal", False), ("Volatile", True)]:
        part = returns.loc[volatile.index[volatile == flag]]
        portfolio = part["Portfolio"]
        correlations[name] = part.drop(columns="Portfolio").corr()
        summary.append({
            "regime": name, "days": len(part), "share_of_days": len(part) / len(volatile),
            "daily_volatility": portfolio.std(ddof=1), "average_return": portfolio.mean(),
            "worst_day": portfolio.min(), "best_day": portfolio.max(),
            "share_of_days_losing_2_percent": float((portfolio < -0.02).mean()),
            "average_correlation": average_correlation(correlations[name]),
        })
    return pd.DataFrame(summary), correlations


def exceptions_by_regime(aligned: pd.DataFrame, volatile: pd.Series, window: int) -> pd.DataFrame:
    """VaR exception rates on normal and on volatile days."""
    part = aligned[aligned["window"] == window]
    part = part.assign(regime=part["date"].map(volatile).map({True: "Volatile", False: "Normal"}))
    return (
        part.groupby(["confidence", "model", "regime"])["exception"].agg(days="size", exceptions="sum", rate="mean")
        .reset_index().sort_values(["confidence", "model", "regime"], ascending=[False, True, True], ignore_index=True)
    )
