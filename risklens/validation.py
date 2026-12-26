"""Look for problems in price data. These functions REPORT; they never fix."""

import numpy as np
import pandas as pd


def simple_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """R_t = P_t / P_(t-1) - 1. The first row is always empty."""
    return prices / prices.shift(1) - 1


def find_stale_prices(prices: pd.DataFrame) -> pd.Series:
    """Count, per ticker, the days when the price equals the previous day's.

    A repeat is a hint, not proof, of stale data: real prices sometimes close
    unchanged. prices.diff() is today minus yesterday, so 0 means "no change".
    Days next to a missing price are not counted, because NaN == 0 is False.
    """
    return (prices.diff() == 0).sum()


def validate_prices(prices: pd.DataFrame, large_move_limit: float) -> pd.DataFrame:
    """Return a table of issues with columns: check, ticker, date, value."""
    if prices.empty:
        raise ValueError("Price table is empty.")
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise TypeError("Price table must be indexed by dates.")

    issues: list[dict] = []

    def add(check: str, ticker: str, date: pd.Timestamp | None, value: float | None) -> None:
        issues.append({"check": check, "ticker": ticker, "date": date, "value": value})

    # 1. Each date must appear once, in time order.
    for date in prices.index[prices.index.duplicated()]:
        add("duplicate_date", "ALL", date, None)
    if not prices.index.is_monotonic_increasing:
        add("dates_not_sorted", "ALL", None, None)

    # 2. Every asset unchanged on the same day suggests a stale feed or a holiday.
    if prices.shape[1] > 1:
        for date in prices.index[(prices.diff() == 0).all(axis=1)]:
            add("all_prices_repeated", "ALL", date, None)

    # Impossible prices are reported once, then left out of the return check.
    impossible = np.isinf(prices) | (prices <= 0)
    returns = simple_returns(prices.mask(impossible))

    for ticker in prices.columns:
        price = prices[ticker]
        move = returns[ticker]

        # 3. Missing prices.
        for date in price.index[price.isna()]:
            add("missing_price", ticker, date, None)

        # 4. A share price cannot be infinite, zero or negative.
        for date, value in price[np.isinf(price)].items():
            add("infinite_price", ticker, date, value)
        for date, value in price[(price <= 0) & ~np.isinf(price)].items():
            add("non_positive_price", ticker, date, value)

        # 5. Suspiciously large one-day moves. Suspicious does not mean wrong.
        for date, value in move[move.abs() > large_move_limit].items():
            add("large_move", ticker, date, round(value, 4))

    return pd.DataFrame(issues, columns=["check", "ticker", "date", "value"])
