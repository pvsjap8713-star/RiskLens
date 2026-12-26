"""Clean raw prices using a written policy. Every change is logged.

CLEANING POLICY
1. Raw data is never edited. Cleaning works on a copy.
2. Exact duplicate rows: keep one. Same date with different prices: stop.
3. Dates on which NSE was closed are removed.
4. Infinite, zero and negative prices become missing.
5. A price is replaced or added only if we hold an official NSE close for it.
6. No guessing: no forward-filling, no interpolation, no deleting of large moves.
7. Anything still suspicious is UNRESOLVED, and no clean file is saved.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from risklens import nse_data
from risklens.validation import simple_returns, validate_prices

LOG_COLUMNS = ["date", "ticker", "issue", "raw_price", "clean_price", "treatment", "reason", "source"]
VERIFIED_COLUMNS = ["date", "ticker", "nse_close", "nse_prev_close", "issue", "reason", "source"]
SAME_RETURN = 0.0005  # returns within 0.05 percentage points count as equal


@dataclass
class CleaningResult:
    prices: pd.DataFrame  # cleaned copy
    log: pd.DataFrame  # one row per change
    unresolved: pd.DataFrame  # issues a human must still investigate


def load_verified_closes(file: Path) -> pd.DataFrame:
    """Read the hand-checked NSE closes."""
    verified = pd.read_csv(file, parse_dates=["date"])
    if verified.duplicated(["date", "ticker"]).any():
        raise ValueError("verified_closes.csv lists the same date and ticker twice.")
    if not (verified[["nse_close", "nse_prev_close"]] > 0).all().all():
        raise ValueError("verified_closes.csv contains a missing or non-positive price.")
    return verified.sort_values(["date", "ticker"])


def clean_prices(
    raw: pd.DataFrame,
    verified: pd.DataFrame,
    non_trading_dates: dict[str, str],
    large_move_limit: float,
    max_date: pd.Timestamp | None = None,
) -> CleaningResult:
    """Apply the cleaning policy to a copy of the raw prices."""
    prices = raw.copy().astype(float)
    log: list[dict] = []

    def record(date, ticker, issue, raw_price, clean_price, treatment, reason, source="") -> None:
        values = [date, ticker, issue, raw_price, clean_price, treatment, reason, source]
        log.append(dict(zip(LOG_COLUMNS, values)))

    # Step 1: duplicate dates, then time order.
    for date in prices.index[prices.index.duplicated()].unique():
        if len(prices.loc[[date]].drop_duplicates()) > 1:
            raise ValueError(f"Conflicting prices for {date:%Y-%m-%d}. Investigate the source.")
        record(date, "ALL", "duplicate_date", None, None, "kept one row", "Rows are identical")
    prices = prices[~prices.index.duplicated()].sort_index()

    # Step 2: days on which the exchange was closed.
    for day, reason in non_trading_dates.items():
        date = pd.Timestamp(day)
        if date in prices.index:
            prices = prices.drop(index=date)
            record(date, "ALL", "not_a_trading_day", None, None, "row removed", reason)

    # Step 3: impossible prices become missing.
    impossible = np.isinf(prices) | (prices <= 0)
    for ticker in prices.columns:
        for date, value in prices.loc[impossible[ticker], ticker].items():
            record(date, ticker, "impossible_price", value, None, "set to missing", "Not a valid price")
    prices = prices.mask(impossible)

    # Step 4: official NSE closes, oldest first.
    # clean price = previous clean price * (NSE close / NSE previous close)
    # A ratio works for adjusted prices, whatever dividends or splits come later.
    upper = prices.index.max() if max_date is None else max_date
    in_scope = verified[
        verified["ticker"].isin(prices.columns)
        & (verified["date"] > prices.index.min())
        & (verified["date"] <= upper)
    ]
    for row in in_scope.itertuples():
        earlier = prices.loc[prices.index < row.date, row.ticker]
        previous = earlier.iloc[-1]
        if pd.isna(previous):
            continue  # stays missing, so step 5 reports it
        new_price = previous * row.nse_close / row.nse_prev_close

        is_new_date = row.date not in prices.index
        old_price = np.nan if is_new_date else prices.at[row.date, row.ticker]
        if abs(old_price - new_price) / previous <= SAME_RETURN:
            continue  # the source already agrees with NSE

        prices.loc[row.date, row.ticker] = new_price
        prices = prices.sort_index()
        if pd.isna(old_price):
            treatment = "added from NSE close"
        else:
            treatment = "replaced using NSE close"
        record(row.date, row.ticker, row.issue, old_price, new_price, treatment, row.reason, row.source)

    # Step 5: check again. A large move is accepted only if NSE confirms it.
    unresolved = validate_prices(prices, large_move_limit)
    confirmed = set(zip(in_scope["date"], in_scope["ticker"]))
    explained = [
        issue.Index
        for issue in unresolved.itertuples()
        if issue.check == "large_move" and (issue.date, issue.ticker) in confirmed
    ]
    unresolved = unresolved.drop(index=explained).reset_index(drop=True)

    prices.index.name = "Date"
    return CleaningResult(prices, pd.DataFrame(log, columns=LOG_COLUMNS), unresolved)


def auto_verify_with_nse(
    raw: pd.DataFrame,
    existing_verified: pd.DataFrame,
    non_trading_dates: dict[str, str],
    large_move_limit: float,
    end_exclusive: str,
) -> tuple[pd.DataFrame, dict[str, str], list[str]]:
    """Verify new data issues and recent missing weekdays against official NSE bhavcopies.

    Never edits reference/verified_closes.csv and never repairs moves above large_move_limit
    (those remain unresolved for human review, e.g. splits or demergers).
    """
    issues = validate_prices(raw, large_move_limit)
    already = set(zip(existing_verified["date"], existing_verified["ticker"]))
    closed = {pd.Timestamp(day) for day in non_trading_dates}
    clean_raw = raw[~raw.index.duplicated()].sort_index()
    returns = simple_returns(clean_raw.mask(np.isinf(clean_raw) | (clean_raw <= 0)))
    rows: list[dict] = []
    auto_holidays: dict[str, str] = {}
    warnings: list[str] = []
    added: set[tuple[pd.Timestamp, str]] = set()

    def add_row(day: pd.Timestamp, ticker: str, close: float, prev: float, issue: str, reason: str) -> None:
        key = (day, ticker)
        if key in already or key in added:
            return
        if prev <= 0 or close <= 0 or abs(close / prev - 1) > large_move_limit:
            return  # leave extreme moves unresolved for explicit human review
        added.add(key)
        rows.append({
            "date": day, "ticker": ticker, "nse_close": close, "nse_prev_close": prev,
            "issue": issue, "reason": reason, "source": nse_data.daily_file_url(day),
        })

    def fetch_day(day: pd.Timestamp) -> tuple[bool, pd.DataFrame | None]:
        try:
            return True, nse_data.official_closes_or_none(day)
        except nse_data.NseUnavailable as problem:
            warnings.append(f"{day:%Y-%m-%d}: {problem}")
            return False, None

    # 1. Dates where every asset repeated the previous close (holiday or stale feed).
    for day in sorted(issues.loc[issues["check"] == "all_prices_repeated", "date"].dropna().unique()):
        if day in closed:
            continue
        ok, table = fetch_day(day)
        if not ok:
            continue
        if table is None:
            auto_holidays[f"{day:%Y-%m-%d}"] = "NSE holiday (no official bhavcopy)"
            continue
        for ticker in clean_raw.columns:
            symbol = nse_data.symbol_on(ticker.removesuffix(".NS"), day)
            if symbol not in table.index or day not in returns.index:
                continue
            nse_row = table.loc[symbol]
            yahoo_ret = returns.at[day, ticker]
            nse_ret = float(nse_row["close"]) / float(nse_row["previous_close"]) - 1 if nse_row["previous_close"] > 0 else np.nan
            if pd.notna(yahoo_ret) and pd.notna(nse_ret) and abs(yahoo_ret - nse_ret) > SAME_RETURN:
                add_row(day, ticker, float(nse_row["close"]), float(nse_row["previous_close"]),
                        "previous_close_repeated", "Yahoo repeated prior close; auto-verified from NSE")

    # 2. Missing prices (e.g. Yahoo drops one ETF on a normal trading day).
    missing_issues = issues[issues["check"] == "missing_price"]
    for day, group in missing_issues.groupby("date"):
        if day in closed:
            continue
        ok, table = fetch_day(day)
        if not ok:
            continue
        if table is None:
            if len(group) == len(clean_raw.columns):
                auto_holidays[f"{day:%Y-%m-%d}"] = "NSE holiday (no official bhavcopy)"
            continue
        for ticker in group["ticker"]:
            symbol = nse_data.symbol_on(ticker.removesuffix(".NS"), day)
            if symbol not in table.index:
                continue
            nse_row = table.loc[symbol]
            add_row(day, ticker, float(nse_row["close"]), float(nse_row["previous_close"]),
                    "missing_price", "Yahoo has no price; auto-verified from NSE")

    # 3. Normal weekdays after the last human-audited date that Yahoo skipped entirely.
    if not existing_verified.empty and not clean_raw.empty:
        scan_start = max(existing_verified["date"].max(), clean_raw.index.min()) + pd.Timedelta(days=1)
        scan_end = pd.Timestamp(end_exclusive) - pd.Timedelta(days=1)
        if scan_start <= scan_end:
            for day in pd.bdate_range(scan_start, scan_end):
                if day in clean_raw.index or day in closed or f"{day:%Y-%m-%d}" in auto_holidays:
                    continue
                ok, table = fetch_day(day)
                if not ok or table is None:
                    continue
                for ticker in clean_raw.columns:
                    symbol = nse_data.symbol_on(ticker.removesuffix(".NS"), day)
                    if symbol not in table.index:
                        continue
                    nse_row = table.loc[symbol]
                    add_row(day, ticker, float(nse_row["close"]), float(nse_row["previous_close"]),
                            "session_missing", "Normal NSE trading day missing from Yahoo; auto-verified from NSE")

    auto_df = pd.DataFrame(rows, columns=VERIFIED_COLUMNS)
    if not auto_df.empty:
        auto_df = auto_df.sort_values(["date", "ticker"], ignore_index=True)
    return auto_df, auto_holidays, warnings
