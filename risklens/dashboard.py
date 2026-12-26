"""Calculations behind the dashboard. No Streamlit here, so everything can be tested.

Two kinds of results are kept strictly apart:
- LIVE results are recalculated for the portfolio the user applied, including its
  own backtest if the user asks for one.
- BASELINE backtests are read from the files saved by Stage 4. They describe the
  original portfolio in config.py only and say nothing about any other portfolio.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from risklens import backtesting, config, stress
from risklens.analytics import PortfolioAnalysis, analyse_portfolio
from risklens.backtest_report import BacktestAnalysis
from risklens.custom_data import asset_class, scenarios_for
from risklens.data_loader import file_fingerprint
from risklens.risk_report import RiskAnalysis, analyse_risk
from risklens.nse_data import clean_symbol, former_symbols, symbol_list
from risklens.stage4 import backtest_settings

TOLERANCE = 0.005  # percentage points; hides rounding, not real mistakes


# --- Portfolio ---


def display_names(tickers: list[str]) -> dict[str, str]:
    """Short labels for charts: company names for the original assets, symbols for the rest."""
    return {ticker: config.TICKERS.get(ticker, ticker.removesuffix(".NS")) for ticker in tickers}


def sidebar_labels(tickers: list[str]) -> dict[str, str]:
    """Compact single-line names for the narrow sidebar allocation inputs."""
    short = {
        "RELIANCE.NS": "Reliance",
        "GOLDBEES.NS": "Gold ETF",
    }
    return {ticker: short.get(ticker, config.TICKERS.get(ticker, ticker.removesuffix(".NS"))) for ticker in tickers}


def describe_symbol(symbol: str) -> str:
    """'INFY: Infosys Limited (Stock)' for the search box."""
    symbols = symbol_list()
    former = f", formerly {', '.join(former_symbols()[symbol])}" if symbol in former_symbols() else ""
    return f"{symbol}: {symbols.loc[symbol, 'name']} ({symbols.loc[symbol, 'type']}{former})"


def ticker_to_add(text: str | None, selected: list[str]) -> str:
    """Turn the user's choice into a Yahoo ticker, or explain why it cannot be added."""
    symbol = clean_symbol(text)
    if symbol not in symbol_list().index:
        raise ValueError(f"{symbol} is not in the list of NSE stocks and ETFs.")
    ticker = f"{symbol}.NS"
    if ticker in selected:
        raise ValueError(f"{ticker.removesuffix('.NS')} is already in the portfolio.")
    if len(selected) >= config.MAX_ASSETS:
        raise ValueError(f"A portfolio can hold at most {config.MAX_ASSETS} assets. Remove one first.")
    return ticker


def equal_percentages(tickers: list[str]) -> dict[str, float]:
    """Equal shares with two decimals that add up to exactly 100."""
    share = round(100 / len(tickers), 2)
    result = dict.fromkeys(tickers, share)
    result[tickers[-1]] = round(100 - share * (len(tickers) - 1), 2)
    return result


def allocation_total(percentages: dict[str, float | None]) -> float:
    return sum(value or 0.0 for value in percentages.values())


def allocation_problem(
    percentages: dict[str, float | None],
    names: dict[str, str],
    *,
    min_assets: int | None = None,
    max_assets: int | None = None,
) -> str | None:
    """Explain what is wrong with an allocation, or return None if it is usable."""
    min_n = config.MIN_ASSETS if min_assets is None else min_assets
    max_n = config.MAX_ASSETS if max_assets is None else max_assets
    if len(percentages) < min_n:
        return f"Choose at least {min_n} asset{'s' if min_n != 1 else ''}."
    if len(percentages) > max_n:
        return f"Choose at most {max_n} assets."
    for ticker, value in percentages.items():
        if value is None or value != value:  # empty, or not a number
            return f"Enter a percentage for {names.get(ticker, ticker)}. Use 0 to leave it out."
        if not 0 <= value <= 100:
            return f"{names.get(ticker, ticker)} must be between 0% and 100%."
    total = allocation_total(percentages)
    if abs(total - 100) > TOLERANCE:
        difference = abs(total - 100)
        action = "Add" if total < 100 else "Remove"
        return f"The allocation adds up to {total:.2f}%, not 100%. {action} {difference:.2f} percentage points."
    return None


def to_weights(percentages: dict[str, float]) -> dict[str, float]:
    """Turn percentages into weights. Call allocation_problem first."""
    total = allocation_total(percentages)
    return {ticker: value / total for ticker, value in percentages.items()}


def same_allocation(first: dict[str, float], second: dict[str, float]) -> bool:
    return set(first) == set(second) and all(abs(first[t] - second[t]) < 1e-6 for t in first)


def describe_allocation(weights: dict[str, float], names: dict[str, str]) -> str:
    """'Infosys 60%, ITC 40%'"""
    return ", ".join(f"{names.get(t, t)} {w * 100:.4g}%" for t, w in weights.items() if w > 0)


# --- Live results ---


@dataclass
class LiveResults:
    """Everything the dashboard shows for the applied allocation."""

    weights: dict[str, float]
    portfolio: PortfolioAnalysis  # history
    risk: RiskAnalysis  # past one-day-ahead estimates and the estimate for the next day
    crises: pd.DataFrame
    crisis_contributions: pd.DataFrame
    scenarios: pd.DataFrame
    shocks: dict[str, dict[str, float]]
    regimes: pd.DataFrame
    correlations: dict[str, pd.DataFrame]
    volatile: pd.Series
    threshold: float
    latest_var: float  # headline Historical VaR for the next day
    portfolio_value: float
    names: dict[str, str]
    classes: dict[str, str]  # used by the general stress scenarios

    def next_day(self, model: str, window: int, confidence: float) -> pd.Series:
        """One row of the next-day estimates."""
        rows = self.risk.latest.query("model == @model and window == @window and confidence == @confidence")
        return rows.iloc[0]


def covered_crises(first_date: pd.Timestamp) -> dict[str, tuple[str, str, str]]:
    """Only the crises for which every asset already had prices."""
    return {name: period for name, period in config.CRISIS_PERIODS.items() if pd.Timestamp(period[0]) >= first_date}


def calculate(prices: pd.DataFrame, weights: dict[str, float], *, portfolio_value: float | None = None) -> LiveResults:
    """Recalculate history, next-day risk and stress tests with the Stage 2, 3 and 4 functions."""
    value_inr = float(config.PORTFOLIO_VALUE_INR if portfolio_value is None else portfolio_value)
    if not (value_inr > 0):
        raise ValueError("Portfolio value must be greater than zero.")
    portfolio = analyse_portfolio(prices, weights, config.TRADING_DAYS_PER_YEAR)
    returns = portfolio.returns
    risk = analyse_risk(
        returns["Portfolio"], config.VAR_WINDOWS, config.CONFIDENCE_LEVELS, config.EWMA_LAMBDA,
        value_inr,
    )
    periods = covered_crises(prices.index[0])
    if not periods:
        raise ValueError("The common price history covers none of the crisis periods.")
    crises, contributions = stress.crisis_analysis(
        returns.drop(columns="Portfolio"), portfolio.weights, periods, prices.index[0]
    )
    shocks = scenarios_for(weights)
    volatile, threshold = stress.volatile_days(returns["Portfolio"], config.VOLATILITY_DAYS)
    regimes, correlations = stress.compare_regimes(returns, volatile)
    window, confidence = config.VAR_WINDOWS[0], config.CONFIDENCE_LEVELS[0]
    headline = risk.latest.query("model == 'Historical' and window == @window and confidence == @confidence")
    return LiveResults(
        weights=weights, portfolio=portfolio, risk=risk, crises=crises, crisis_contributions=contributions,
        scenarios=stress.hypothetical_losses(shocks, portfolio.weights),
        shocks=shocks, regimes=regimes, correlations=correlations, volatile=volatile,
        threshold=threshold, latest_var=float(headline["var"].iloc[0]),
        portfolio_value=value_inr,
        names=display_names(list(prices.columns)),
        classes={ticker: asset_class(ticker) for ticker in prices.columns},
    )


def backtest_portfolio(results: LiveResults) -> BacktestAnalysis:
    """A new backtest of the applied portfolio, from its own one-day-ahead forecasts."""
    returns, window = results.portfolio.returns["Portfolio"], config.VAR_WINDOWS[0]
    aligned = backtesting.align_losses(returns, results.risk.rolling)
    tests = backtesting.backtest(aligned)
    days = int(tests["days"].iloc[0])
    return BacktestAnalysis(
        aligned=aligned, results=tests,
        yearly={level: backtesting.exceptions_by_year(aligned, window, level) for level in config.CONFIDENCE_LEVELS},
        power=backtesting.kupiec_power(sorted({250, 500, days}), config.CONFIDENCE_LEVELS, config.SIGNIFICANCE),
        window=window, significance=config.SIGNIFICANCE, weights=results.portfolio.weights,
    )


# --- Baseline backtest ---


def load_baseline(folder: Path) -> BacktestAnalysis:
    """Read the saved Stage 4 backtest, or stop if it is missing, edited or outdated."""
    rerun = "Run: python run_stage4.py"
    record_file = folder / "record.json"
    if not record_file.exists():
        raise ValueError(f"No saved backtest with a record of its settings was found. {rerun}")
    record = json.loads(record_file.read_text(encoding="utf-8"))

    current = json.loads(json.dumps(backtest_settings(config.WEIGHTS)))
    changed = [key for key, value in current.items() if record["settings"].get(key) != value]
    if changed:
        raise ValueError(f"The saved backtest is outdated (changed: {', '.join(changed)}). {rerun}")
    for name, fingerprint in record["files"].items():
        if not (folder / name).exists() or file_fingerprint(folder / name) != fingerprint:
            raise ValueError(f"{name} is missing or was changed after Stage 4 saved it. {rerun}")

    yearly = pd.read_csv(folder / "exceptions_by_year.csv")
    return BacktestAnalysis(
        aligned=pd.read_csv(folder / "aligned_forecasts.csv", parse_dates=["date", "last_data_used"]),
        results=pd.read_csv(folder / "backtest_results.csv", parse_dates=["first_date", "last_date"]),
        yearly={
            level: yearly[yearly["confidence"] == level].drop(columns="confidence").reset_index(drop=True)
            for level in config.CONFIDENCE_LEVELS
        },
        power=pd.read_csv(folder / "kupiec_power.csv"),
        window=config.VAR_WINDOWS[0], significance=config.SIGNIFICANCE,
        weights=pd.Series({ticker: record["settings"]["weights"][ticker] for ticker in config.WEIGHTS}),
    )
