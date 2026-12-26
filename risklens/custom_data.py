"""Prices for portfolios chosen by the user.

The five original assets were compared with NSE on every date in Stage 1b, so
their clean prices are used as they are. A NEW asset has not been checked, and the
repairs made for the original assets are never copied to it. It gets its own checks:

1. Its dates are compared with the verified NSE calendar from Stage 1b.
2. Missing prices, large moves, and dates on which Yahoo was wrong for the whole
   market are compared with the asset's OWN official NSE closes.
3. A price is repaired only from such an official close, and every change is logged.
4. Anything that cannot be confirmed BLOCKS the calculation.

What this cannot find: small Yahoo errors on other dates, and corporate actions such
as demergers that move the price by less than the large-move limit.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from risklens import config
from risklens.clean_data import active_end_date
from risklens.cleaning import SAME_RETURN
from risklens.data_loader import file_fingerprint, reason_not_reusable
from risklens.data_provider import get_provider
from risklens.nse_data import NseUnavailable, official_closes, symbol_list, symbol_on
from risklens.outputs import publish
from risklens.validation import find_stale_prices, simple_returns, validate_prices

MAX_MISSING = 25  # more gaps than this means the history is not usable
MIN_RETURNS = 750  # 500 for the longest window, plus about one year of forecasts
MAX_REPAIR_DAYS = 5  # a longer disagreement with NSE is not a simple data error
MANY_REPEATS = 0.05  # warn when the price is unchanged on more than 5% of days
# Yahoo's closes were wrong or repeated for all five original assets on these dates.
SUSPECT_DATES = [pd.Timestamp("2025-03-18"), pd.Timestamp("2025-05-02")]
LOG_COLUMNS = ["asset", "date", "yahoo_price", "price_used", "treatment", "reason"]
EXTREME_MOVE_COLUMNS = [
    "ticker", "date", "recorded_return", "nse_close", "nse_prev_close",
    "source", "verification_result", "corporate_action_assessment", "notes", "reviewed_at",
]
EXTREME_RETURN_TOLERANCE = 0.005  # 0.5% tolerance between stored review return and live feed return


def load_verified_extreme_moves(file: Path | None = None) -> pd.DataFrame:
    """Load the auditable registry of reviewed extreme daily moves (> large_move_limit)."""
    path = file or config.EXTREME_MOVES_FILE
    if not path.exists():
        return pd.DataFrame(columns=EXTREME_MOVE_COLUMNS)
    table = pd.read_csv(path, keep_default_na=False)
    if table.empty:
        return pd.DataFrame(columns=EXTREME_MOVE_COLUMNS)
    table["date"] = pd.to_datetime(table["date"]).dt.strftime("%Y-%m-%d")
    table["recorded_return"] = pd.to_numeric(table["recorded_return"], errors="coerce")
    return table


def classify_large_moves(
    ticker: str,
    large_moves: pd.DataFrame,
    registry: pd.DataFrame | None = None,
) -> tuple[list[dict], list[str], list[str]]:
    """Classify NSE-matched large moves into verified tail events vs. blocking issues.

    Returns (verified_records, info_messages, blocking_problems).
    Genuine verified movements are kept untouched for VaR, ES, backtesting and stress tests.
    """
    if large_moves is None or large_moves.empty:
        return [], [], []

    table = load_verified_extreme_moves() if registry is None else registry
    sym = ticker.removesuffix(".NS")
    lookup: dict[str, dict] = {}
    if table is not None and not table.empty:
        sub = table[table["ticker"] == ticker]
        for row in sub.to_dict(orient="records"):
            dt_key = pd.Timestamp(row["date"]).strftime("%Y-%m-%d")
            lookup[dt_key] = row

    verified_records: list[dict] = []
    verified_labels: list[str] = []
    blocking_problems: list[str] = []
    unresolved_labels: list[str] = []

    for move in large_moves.itertuples():
        dt_key = pd.Timestamp(move.date).strftime("%Y-%m-%d")
        ret_val = float(move.one_day_move)
        entry = lookup.get(dt_key)

        if entry is None:
            unresolved_labels.append(f"{pd.Timestamp(move.date):%d %b %Y} ({ret_val:+.1%})")
            continue

        result = str(entry.get("verification_result", "")).strip()
        recorded = entry.get("recorded_return")
        if result == "verified_market_move":
            if recorded is None or not np.isfinite(float(recorded)) or abs(float(recorded) - ret_val) > EXTREME_RETURN_TOLERANCE:
                blocking_problems.append(
                    f"{sym}: the move on {pd.Timestamp(move.date):%d %b %Y} ({ret_val:+.1%}) differs from the "
                    f"independently reviewed return ({float(recorded):+.1%}) and requires re-verification."
                )
                continue
            verified_records.append({
                "ticker": ticker,
                "date": dt_key,
                "recorded_return": ret_val,
                "nse_close": None if entry.get("nse_close") in ("", None) else float(entry["nse_close"]),
                "nse_prev_close": None if entry.get("nse_prev_close") in ("", None) else float(entry["nse_prev_close"]),
                "source": str(entry.get("source", "")),
                "verification_result": result,
                "corporate_action_assessment": str(entry.get("corporate_action_assessment", "")),
                "notes": str(entry.get("notes", "")),
                "reviewed_at": str(entry.get("reviewed_at", "")),
            })
            verified_labels.append(f"{pd.Timestamp(move.date):%d %b %Y}: {ret_val:+.1%}")
        elif result == "confirmed_corporate_action":
            blocking_problems.append(
                f"{sym}: the move on {pd.Timestamp(move.date):%d %b %Y} ({ret_val:+.1%}) is a confirmed corporate-action "
                f"effect ({entry.get('corporate_action_assessment') or 'unadjusted discontinuity'}) and cannot be treated as a normal return."
            )
        elif result == "confirmed_data_error":
            blocking_problems.append(
                f"{sym}: the observation on {pd.Timestamp(move.date):%d %b %Y} ({ret_val:+.1%}) is a confirmed data error "
                f"({entry.get('notes') or 'rejected during review'})."
            )
        else:
            unresolved_labels.append(f"{pd.Timestamp(move.date):%d %b %Y} ({ret_val:+.1%})")

    if unresolved_labels:
        blocking_problems.append(
            f"{sym}: large price move(s) matched NSE mechanically but have not yet been independently verified "
            f"against corporate actions and market records: {', '.join(unresolved_labels)}. "
            "Remove this asset or add an audited verification record; RiskLens does not ask users to blindly certify exchange data."
        )

    info_messages: list[str] = []
    if verified_labels:
        info_messages.append(
            f"{sym} experienced unusually large price movement(s) ({', '.join(verified_labels)}). "
            "These observations have been independently verified against official NSE records and corporate-action "
            "checks, and are included unchanged in the risk analysis."
        )
    return verified_records, info_messages, blocking_problems


class DataBlocked(ValueError):
    """The data is not reliable enough. moves lists large moves the user may review."""

    def __init__(self, problems: list[str], moves: pd.DataFrame | None = None):
        super().__init__(" ".join(problems) or "Large price moves need your review.")
        self.problems = problems
        self.moves = moves


@dataclass
class AssetData:
    ticker: str
    prices: pd.Series
    checked: str
    warnings: list[str] = field(default_factory=list)
    log: list[dict] = field(default_factory=list)


@dataclass
class PreparedData:
    prices: pd.DataFrame  # common dates of all assets
    summary: pd.DataFrame  # one row per asset
    log: pd.DataFrame  # every change made to a new asset
    warnings: list[str]


# --- Download ---


def download_history(ticker: str, end: str | None = None) -> pd.DataFrame:
    """Adjusted closes with dividends and splits, from the active real market-data provider."""
    end_date = end or active_end_date()
    try:
        return get_provider().fetch_history(ticker, config.START_DATE, end_date)
    except Exception as problem:  # providers raise many different error types
        name = ticker.removesuffix(".NS")
        message = str(problem)
        if "returned no prices" in message:
            raise DataBlocked([f"{message} Check the symbol and your internet connection."]) from problem
        raise DataBlocked([f"{name}: the download failed ({problem}). Check your internet connection."]) from problem


def load_history(ticker: str) -> pd.DataFrame:
    """Reuse the saved raw download if it matches the current dates and was not edited."""
    end = active_end_date()
    file = config.CUSTOM_FOLDER / f"{ticker}.csv"
    request = {"source": "Yahoo Finance adjusted close with actions", "ticker": ticker,
               "start": config.START_DATE, "end_exclusive": end}
    try:
        reason = reason_not_reusable(file, request)
    except ValueError as problem:
        raise DataBlocked([f"data/custom/{file.name} was edited after it was downloaded. Delete it and apply the "
                           "portfolio again."]) from problem
    if reason:
        table = download_history(ticker)

        def write(folder: Path) -> None:
            table.to_csv(folder / file.name)
            info = request | {"downloaded_at": datetime.now().isoformat(timespec="seconds"),
                              "sha256": file_fingerprint(folder / file.name)}
            (folder / file.name).with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")

        publish(file.parent, [file.name, file.with_suffix(".json").name], write)
    return pd.read_csv(file, index_col="Date", parse_dates=True)


# --- Checks for one new asset ---


def official_return(ticker: str, day: pd.Timestamp, history: pd.DataFrame) -> float:
    """The asset's own one-day return from the NSE file, adjusted like Yahoo's prices.

    return = close * split / (previous close - dividend) - 1
    NSE's previous close is not adjusted, so a split or dividend on that day must be included.
    """
    symbol = symbol_on(ticker.removesuffix(".NS"), day)
    table = official_closes(day)
    if symbol not in table.index:
        raise KeyError(symbol)
    row = table.loc[symbol]
    splits = history["split"].where(history["split"] > 0, 1.0)
    on_day = float(splits.get(day, 1.0))
    # Yahoo states dividends in today's units, so undo the splits that came later.
    dividend = float(history["dividend"].get(day, 0.0)) * float(splits[splits.index > day].prod()) * on_day
    adjusted_previous = float(row["previous_close"]) - dividend
    if not np.isfinite(adjusted_previous) or adjusted_previous <= 0:
        raise DataBlocked([
            f"{ticker.removesuffix('.NS')}: dividend or split data on {day:%d %b %Y} makes the "
            "adjusted previous close zero or negative, so the NSE return cannot be calculated."
        ])
    return float(row["close"] * on_day / adjusted_previous - 1)


def check_asset(ticker: str, history: pd.DataFrame, calendar: pd.DatetimeIndex) -> tuple[AssetData, pd.DataFrame]:
    """Check one new asset against NSE. Returns its prices and the large moves that remain."""
    name = ticker.removesuffix(".NS")
    log: list[dict] = []

    def record(day, before, after, treatment, reason) -> None:
        log.append(dict(zip(LOG_COLUMNS, [name, day, before, after, treatment, reason])))

    if history.index.has_duplicates or not history.index.is_monotonic_increasing:
        raise DataBlocked([f"{name}: Yahoo's dates are repeated or out of order."])
    prices = history["close"].astype(float)
    if (np.isinf(prices) | (prices <= 0)).any():
        raise DataBlocked([f"{name}: Yahoo returned zero, negative or infinite prices."])

    start, last = prices.first_valid_index(), prices.last_valid_index()
    if last < calendar[-1]:
        raise DataBlocked([f"{name}: prices stop on {last:%d %b %Y}. The asset may be suspended or delisted."])
    for day in prices.index.difference(calendar):
        record(day, prices[day], np.nan, "row removed", "NSE was closed on this date")
    prices = prices.reindex(calendar[calendar >= start])

    missing = prices.index[prices.isna()]
    if len(missing) > MAX_MISSING:
        raise DataBlocked([f"{name}: {len(missing)} prices are missing since {start:%d %b %Y}. This is too many to verify."])

    def compare(day: pd.Timestamp) -> bool:
        """Compare one day with NSE. Repair it only if NSE proves it wrong. Returns True if repaired."""
        position = prices.index.get_loc(day)
        if position == 0:
            return False
        try:
            proven = official_return(ticker, day, history)
        except KeyError:
            raise DataBlocked([f"{name}: NSE has no trade on {day:%d %b %Y}, so the price cannot be confirmed."])
        before, previous = prices.iloc[position], prices.iloc[position - 1]
        after = previous * (1 + proven)
        if not np.isnan(before) and abs(before - after) / previous <= 2 * SAME_RETURN:
            return False
        prices.iloc[position] = after
        if np.isnan(before):
            record(day, before, after, "added from NSE close", "Yahoo has no price")
        else:
            record(day, before, after, "replaced using NSE close", "Yahoo differs from the official close")
        return True

    def compare_until_equal(day: pd.Timestamp) -> None:
        """After a repair, the following days must soon agree with NSE again.

        If they do not, the price LEVEL changed, for example through a demerger that
        Yahoo and NSE treat differently. Then neither source gives a reliable return.
        """
        position = prices.index.get_loc(day)
        for next_day in prices.index[position: position + MAX_REPAIR_DAYS + 1]:
            if not compare(next_day):
                return
        if position + MAX_REPAIR_DAYS < len(prices):
            raise DataBlocked([f"{name}: Yahoo and NSE disagree from {day:%d %b %Y} onwards. This can happen after a "
                               "demerger or another corporate action, so the returns are not reliable."])

    try:
        for day in missing:
            compare(day)
        for day in SUSPECT_DATES:
            if day in prices.index:
                compare_until_equal(day)
        moves = simple_returns(prices.to_frame())["close"]
        for day in moves.index[moves.abs() > config.LARGE_MOVE_LIMIT]:
            compare_until_equal(day)
    except NseUnavailable as problem:
        raise DataBlocked([f"{name}: {problem}, so its prices cannot be verified. Check your internet connection "
                           "and try again."]) from problem

    issues = validate_prices(prices.to_frame(name), config.LARGE_MOVE_LIMIT)
    others = issues[issues["check"] != "large_move"]
    if not others.empty:
        raise DataBlocked([f"{name}: unresolved data problems: {', '.join(others['check'].unique())}."])
    large = issues.rename(columns={"ticker": "asset", "value": "one_day_move"})[["asset", "date", "one_day_move"]]
    # Whatever is still large must be NSE's own number, not a Yahoo error.
    checked_moves = simple_returns(prices.to_frame("close"))["close"]
    for day in large["date"]:
        try:
            proven = official_return(ticker, day, history)
        except KeyError:
            raise DataBlocked([f"{name}: NSE has no trade on {day:%d %b %Y}, so the large move cannot be confirmed."])
        except NseUnavailable as problem:
            raise DataBlocked([f"{name}: {problem}, so its prices cannot be verified. Check your internet connection "
                               "and try again."]) from problem
        if abs(proven - checked_moves[day]) > 4 * SAME_RETURN:
            raise DataBlocked([f"{name}: the move on {day:%d %b %Y} does not match NSE and could not be repaired."])

    warnings = []
    repeats = float(find_stale_prices(prices.to_frame()).iloc[0]) / len(prices)
    if repeats > MANY_REPEATS:
        warnings.append(f"{name}: the price is unchanged on {repeats:.0%} of days. Volatility and VaR may be understated.")
    if start > calendar[0]:
        warnings.append(f"{name}: history starts on {start:%d %b %Y}.")
    log.sort(key=lambda entry: entry["date"])
    return AssetData(ticker, prices, "Automatic checks", warnings, log), large


# --- The whole portfolio ---


def stage1_repair_counts(log_file: Path | None = None) -> dict[str, int] | None:
    """Per-ticker NSE price additions/replacements recorded by Stage 1b, or None if unavailable."""
    log_file = log_file or config.LOG_FILE
    if not log_file.exists():
        return None
    try:
        table = pd.read_csv(log_file, usecols=["ticker", "treatment"])
    except (OSError, ValueError):
        return None
    repairs = table[table["treatment"].astype(str).str.contains("NSE close", na=False)]
    return repairs["ticker"].value_counts().to_dict()


def prepare_prices(
    tickers: list[str], verified: pd.DataFrame, reviewed: frozenset[tuple[str, str]] = frozenset()
) -> PreparedData:
    """Prices for any selection of assets, on their common dates.

    verified: the clean Stage 1b prices. reviewed: large moves the user confirmed, as (asset, date).
    """
    assets, problems, moves = [], [], []
    stage1_repairs = stage1_repair_counts()
    for ticker in tickers:
        if ticker in verified.columns:
            assets.append(AssetData(ticker, verified[ticker], "Every date compared with NSE (Stage 1b)"))
            continue
        try:
            asset, large = check_asset(ticker, load_history(ticker), verified.index)
        except DataBlocked as blocked:
            problems += blocked.problems
            continue
        assets.append(asset)
        moves.append(large)

    open_moves = pd.concat(moves, ignore_index=True) if moves else pd.DataFrame()
    if not open_moves.empty:
        known = [(m.asset, f"{m.date:%Y-%m-%d}") in reviewed for m in open_moves.itertuples()]
        for asset in assets:
            name = asset.ticker.removesuffix(".NS")
            count = sum(k for k, a in zip(known, open_moves["asset"]) if a == name)
            if count:
                asset.warnings.append(f"{name}: you confirmed {count} large price moves as real.")
        open_moves = open_moves[[not k for k in known]]
    if problems or not open_moves.empty:
        raise DataBlocked(problems, open_moves if not open_moves.empty else None)

    prices = pd.concat({a.ticker: a.prices for a in assets}, axis=1, sort=True).dropna().rename_axis("Date")
    if len(prices) - 1 < MIN_RETURNS:
        youngest = max(assets, key=lambda a: a.prices.index[0])
        raise DataBlocked([
            f"Only {max(len(prices) - 1, 0)} common daily returns are available, but {MIN_RETURNS} are needed. "
            f"{youngest.ticker.removesuffix('.NS')} has the shortest history (from {youngest.prices.index[0]:%d %b %Y})."])

    def repaired_label(asset: AssetData) -> str:
        if asset.ticker in verified.columns:
            return str(stage1_repairs.get(asset.ticker, 0)) if stage1_repairs is not None else "See Stage 1b log"
        return str(sum("NSE close" in entry["treatment"] for entry in asset.log))

    summary = pd.DataFrame({
        "Asset": [a.ticker.removesuffix(".NS") for a in assets],
        "Data check": [a.checked for a in assets],
        "History from": [f"{a.prices.index[0]:%d %b %Y}" for a in assets],
        "Prices repaired from NSE": [repaired_label(a) for a in assets],
    })
    log = pd.DataFrame([entry for a in assets for entry in a.log], columns=LOG_COLUMNS)
    return PreparedData(prices, summary, log, [w for a in assets for w in a.warnings])


# --- Stress scenarios that fit any portfolio ---


def asset_class(ticker: str) -> str:
    """Asset class from the NSE list (Equity, Hybrid, Precious metal, or Debt or cash). Unknown symbols default to Equity."""
    symbols = symbol_list()
    symbol = ticker.removesuffix(".NS")
    return symbols.loc[symbol, "asset_class"] if symbol in symbols.index else "Equity"


def scenarios_for(weights: dict[str, float]) -> dict[str, dict[str, float]]:
    """Hypothetical shocks. The original five assets keep the scenarios of Stage 4.

    Any other selection gets general shocks by asset class: invented round numbers.
    """
    if set(weights) == set(config.TICKERS):
        return config.HYPOTHETICAL_SHOCKS
    classes = {ticker: asset_class(ticker) for ticker in weights}
    scenarios = {
        name: {ticker: shock[classes[ticker]] for ticker in weights}
        for name, shock in config.CLASS_SHOCKS.items()
    }
    largest = max(weights, key=weights.get)
    scenarios[f"Largest holding falls ({largest.removesuffix('.NS')})"] = {
        ticker: -0.25 if ticker == largest else (-0.05 if classes[ticker] == "Equity" else 0.0) for ticker in weights
    }
    return scenarios
