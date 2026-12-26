"""Portfolio calculations. No files and no charts: numbers in, numbers out.

CONVENTIONS
- Returns are simple returns and are written as decimals (0.01 = 1%).
- Returns and drawdowns keep their sign: a loss is negative.
- Volatility and covariance use the sample formula (divide by n - 1).
- One year = a fixed number of trading days, passed in as days_per_year.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from risklens.validation import simple_returns


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Daily asset returns. The first date has no previous price, so it is dropped."""
    returns = simple_returns(prices).iloc[1:]
    if len(returns) < 2:
        raise ValueError("At least three prices per asset are needed.")
    if not np.isfinite(returns).all().all():
        raise ValueError("Returns contain missing or infinite values. Clean the prices first.")
    return returns


def check_weights(weights: dict[str, float], tickers: list[str]) -> pd.Series:
    """Return the weights in ticker order, or stop if they are not usable."""
    if set(weights) != set(tickers):
        raise ValueError(f"Weights must cover exactly these tickers: {tickers}")
    ordered = pd.Series(weights, dtype=float)[tickers]
    if not np.isfinite(ordered).all() or (ordered < 0).any():
        raise ValueError("Weights must be numbers of zero or more (no short positions).")
    if abs(ordered.sum() - 1) > 1e-6:
        raise ValueError(f"Weights must add up to 1, not {ordered.sum():.6f}.")
    return ordered


def portfolio_returns(returns: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """R_p = w1*R1 + w2*R2 + ... for each day.

    Exact for simple returns when the portfolio is reset to the same weights at
    the previous close, with no trading costs.
    """
    return (returns * weights).sum(axis=1).rename("Portfolio")


def annualised_return(returns: pd.Series, days_per_year: int) -> float:
    """Compound growth rate: (1 + total return) ^ (days_per_year / days) - 1."""
    growth = (1 + returns).prod()
    return float(growth ** (days_per_year / len(returns)) - 1)


def annualised_volatility(returns: pd.Series, days_per_year: int) -> float:
    """Daily sample standard deviation * square root of days_per_year."""
    return float(returns.std(ddof=1) * np.sqrt(days_per_year))


def annualised_covariance(returns: pd.DataFrame, days_per_year: int) -> pd.DataFrame:
    """Daily sample covariance matrix * days_per_year."""
    return returns.cov(ddof=1) * days_per_year


def wealth_index(returns: pd.Series, start_date: pd.Timestamp, start_value: float = 100) -> pd.Series:
    """Value over time of start_value invested at the close of start_date."""
    start = pd.Series([start_value], index=[start_date], dtype=float)
    return pd.concat([start, start_value * (1 + returns).cumprod()]).rename(returns.name)


def drawdowns(wealth: pd.Series) -> pd.Series:
    """Fall from the highest value seen SO FAR. Zero at a peak, otherwise negative."""
    return wealth / wealth.cummax() - 1


@dataclass
class MaxDrawdown:
    size: float  # negative, e.g. -0.25
    peak: pd.Timestamp | None  # None if the value never fell
    trough: pd.Timestamp | None
    recovery: pd.Timestamp | None  # None if the old peak was not regained


def max_drawdown(wealth: pd.Series) -> MaxDrawdown:
    """The deepest fall from a peak, with its dates."""
    falls = drawdowns(wealth)
    if falls.min() == 0:
        return MaxDrawdown(0.0, None, None, None)
    trough = falls.idxmin()
    peak_value = wealth[:trough].max()
    peak = wealth[:trough][wealth[:trough] == peak_value].index[-1]
    after = wealth[trough:]
    regained = after.index[after >= peak_value]
    return MaxDrawdown(float(falls.min()), peak, trough, regained[0] if len(regained) else None)


def risk_contributions(covariance: pd.DataFrame, weights: pd.Series) -> pd.DataFrame:
    """Split portfolio volatility into one part per asset.

    portfolio volatility  s_p = sqrt(w' C w)
    marginal contribution     = (C w) / s_p
    risk contribution         = w * marginal contribution   (these add up to s_p)
    share of risk             = risk contribution / s_p     (these add up to 1)
    """
    c_times_w = covariance @ weights
    variance = float(weights @ c_times_w)
    if variance <= 0:
        raise ValueError("Portfolio volatility is zero, so risk cannot be shared out.")
    volatility = np.sqrt(variance)
    marginal = c_times_w / volatility
    return pd.DataFrame(
        {
            "weight": weights,
            "volatility": np.sqrt(np.diag(covariance)),
            "marginal_contribution": marginal,
            "risk_contribution": weights * marginal,
            "share_of_risk": weights * marginal / volatility,
        }
    )


@dataclass
class PortfolioAnalysis:
    weights: pd.Series
    returns: pd.DataFrame  # one column per asset, plus Portfolio
    wealth: pd.DataFrame  # same columns, starting at 100
    performance: pd.DataFrame  # one row per asset, plus Portfolio
    covariance: pd.DataFrame  # annualised
    correlation: pd.DataFrame
    risk: pd.DataFrame
    days_per_year: int


def analyse_portfolio(
    prices: pd.DataFrame, weights: dict[str, float], days_per_year: int
) -> PortfolioAnalysis:
    """Run every Stage 2 calculation on clean prices."""
    ordered = check_weights(weights, list(prices.columns))
    assets = daily_returns(prices)
    returns = pd.concat([portfolio_returns(assets, ordered), assets], axis=1)
    wealth = returns.apply(lambda column: wealth_index(column, prices.index[0]))

    rows = {}
    for name in returns.columns:
        fall = max_drawdown(wealth[name])
        rows[name] = {
            "total_return": wealth[name].iloc[-1] / wealth[name].iloc[0] - 1,
            "annualised_return": annualised_return(returns[name], days_per_year),
            "annualised_volatility": annualised_volatility(returns[name], days_per_year),
            "max_drawdown": fall.size,
            "drawdown_peak": fall.peak,
            "drawdown_trough": fall.trough,
            "drawdown_recovery": fall.recovery,
            "best_day": returns[name].max(),
            "worst_day": returns[name].min(),
        }

    covariance = annualised_covariance(assets, days_per_year)
    return PortfolioAnalysis(
        weights=ordered,
        returns=returns,
        wealth=wealth,
        performance=pd.DataFrame.from_dict(rows, orient="index"),
        covariance=covariance,
        correlation=assets.corr(),
        risk=risk_contributions(covariance, ordered),
        days_per_year=days_per_year,
    )


def risk_adjusted_metrics(
    returns: pd.Series, wealth: pd.Series, days_per_year: int, risk_free_rate: float = 0.0
) -> dict[str, float]:
    """Sharpe, Sortino (arithmetic, daily excess returns) and Calmar ratios.

    rf_daily = (1 + risk_free_rate)^(1 / days_per_year) - 1.
    Downside deviation = sqrt(mean(min(return - rf_daily, 0)^2)).
    """
    if risk_free_rate <= -1:
        raise ValueError("Risk-free rate must be greater than -100%.")
    rf_daily = (1 + risk_free_rate) ** (1 / days_per_year) - 1
    excess = returns - rf_daily
    vol_daily = float(returns.std(ddof=1))
    sharpe = float((excess.mean() / vol_daily) * np.sqrt(days_per_year)) if vol_daily > 0 else np.nan
    downside = np.minimum(excess.to_numpy(dtype=float), 0.0)
    downside_dev = float(np.sqrt(np.mean(downside**2)))
    sortino = float((excess.mean() / downside_dev) * np.sqrt(days_per_year)) if downside_dev > 0 else np.nan
    ann_ret = annualised_return(returns, days_per_year)
    mdd = abs(max_drawdown(wealth).size)
    calmar = float(ann_ret / mdd) if mdd > 0 else np.nan
    return {"sharpe": sharpe, "sortino": sortino, "calmar": calmar, "annualised_return": ann_ret}


def buy_and_hold_comparison(
    prices: pd.DataFrame, weights: dict[str, float], days_per_year: int, cost_bps: float = 0.0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare daily rebalancing (optionally with one-way trading costs) against buy-and-hold.

    cost_bps is charged on the one-way fraction traded at each close (e.g. 10 bps = 0.10%).
    """
    if cost_bps < 0:
        raise ValueError("Transaction cost cannot be negative.")
    ordered = check_weights(weights, list(prices.columns))
    assets = daily_returns(prices)

    # Buy and hold: fixed share counts purchased at the first close.
    units = ordered / prices.iloc[0]
    bh_wealth = (100.0 * (prices * units).sum(axis=1)).rename("Buy and hold")
    bh_returns = bh_wealth.pct_change().iloc[1:]

    # Daily rebalancing with one-way turnover at each close.
    target = ordered.to_numpy(dtype=float)
    cost_rate = cost_bps / 10_000.0
    port_values = [100.0]
    turnovers = []
    for row in assets.to_numpy(dtype=float):
        gross = 1.0 + float(row @ target)
        drifted = target * (1.0 + row) / gross
        one_way = 0.5 * float(np.abs(target - drifted).sum())
        turnovers.append(one_way)
        net = gross * (1.0 - one_way * cost_rate)
        port_values.append(port_values[-1] * net)

    rebal_label = "Daily rebalanced" if cost_bps == 0 else f"Daily rebalanced ({cost_bps:.0f} bps cost)"
    rebal_wealth = pd.Series(port_values, index=prices.index, name=rebal_label)
    rebal_returns = rebal_wealth.pct_change().iloc[1:]
    ann_turnover = float(np.mean(turnovers) * days_per_year)

    wealth = pd.concat([rebal_wealth, bh_wealth], axis=1)
    summary = pd.DataFrame([
        {
            "Strategy": rebal_label,
            "Total return": float(rebal_wealth.iloc[-1] / 100.0 - 1.0),
            "Annualised return": annualised_return(rebal_returns, days_per_year),
            "Annualised volatility": annualised_volatility(rebal_returns, days_per_year),
            "Max drawdown": max_drawdown(rebal_wealth).size,
            "Annual turnover (one-way)": ann_turnover,
        },
        {
            "Strategy": "Buy and hold",
            "Total return": float(bh_wealth.iloc[-1] / 100.0 - 1.0),
            "Annualised return": annualised_return(bh_returns, days_per_year),
            "Annualised volatility": annualised_volatility(bh_returns, days_per_year),
            "Max drawdown": max_drawdown(bh_wealth).size,
            "Annual turnover (one-way)": 0.0,
        },
    ])
    return wealth, summary
