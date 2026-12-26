"""Get adjusted closing prices: download once, then reuse the saved file.

A small JSON file beside the CSV records which tickers and dates it holds.
The CSV is reused only if that record matches the current request.
"""

import hashlib
import json
import shutil
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from risklens.data_provider import get_provider
from risklens.outputs import publish

MAX_EDGE_GAP_DAYS = 10  # longest acceptable gap at either end of the period


def check_request(tickers: list[str], start: str, end: str) -> None:
    """Stop early if the request itself makes no sense."""
    if not tickers or len(set(tickers)) != len(tickers):
        raise ValueError("Tickers must be a non-empty list without repeats.")
    if date.fromisoformat(start) >= date.fromisoformat(end):
        raise ValueError("START_DATE must be before END_DATE.")
    if date.fromisoformat(end) > date.today():
        raise ValueError("END_DATE is in the future, so the file would be incomplete.")


def check_date_boundaries(prices: pd.DataFrame, start: str, end: str) -> None:
    """Every date must satisfy start <= date < end, and the period must be covered."""
    first, last = prices.index.min(), prices.index.max()
    start_day, end_day = pd.Timestamp(start), pd.Timestamp(end)
    if first < start_day or last >= end_day:
        raise ValueError(f"Prices ({first:%Y-%m-%d} to {last:%Y-%m-%d}) fall outside the request.")
    if (first - start_day).days > MAX_EDGE_GAP_DAYS or (end_day - last).days > MAX_EDGE_GAP_DAYS:
        raise ValueError(f"Prices cover only {first:%Y-%m-%d} to {last:%Y-%m-%d}.")


def download_prices(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Download adjusted closes through the active real market-data provider."""
    return get_provider().fetch_prices(tickers, start, end)


def file_fingerprint(file: Path) -> str:
    """A code that changes if even one character of the file changes."""
    return hashlib.sha256(file.read_bytes()).hexdigest()


def reason_not_reusable(file: Path, request: dict) -> str | None:
    """Return why the saved file cannot be used, or None if it matches."""
    info_file = file.with_suffix(".json")
    if not file.exists():
        return "no saved file"
    if not info_file.exists():
        return "saved file has no record of its tickers and dates"
    info = json.loads(info_file.read_text(encoding="utf-8"))
    for key, wanted in request.items():
        if info.get(key) != wanted:
            return f"{key} changed from {info.get(key)} to {wanted}"
    if info.get("sha256") != file_fingerprint(file):
        raise ValueError(
            f"{file.name} was edited after download. Raw data must stay untouched. "
            "Run again with --refresh to download a fresh copy."
        )
    return None


def load_prices(
    tickers: list[str], start: str, end: str, file: Path, refresh: bool = False
) -> pd.DataFrame:
    """Return raw prices, reusing the saved file only when it matches the request."""
    check_request(tickers, start, end)
    request = {
        "source": "Yahoo Finance adjusted close",
        "tickers": sorted(tickers),
        "start": start,
        "end_exclusive": end,
    }

    reason = "refresh requested" if refresh else reason_not_reusable(file, request)
    if reason:
        print(f"Downloading prices ({reason}) ...")
        prices = download_prices(tickers, start, end)
        check_date_boundaries(prices, start, end)

        names = [file.name, file.with_suffix(".json").name]
        backup = f"{file.stem}_replaced_{datetime.now():%Y%m%d_%H%M%S}.csv"
        if file.exists():
            names.append(backup)
            print(f"The previous raw file will be kept as {backup}")

        def write(folder: Path) -> None:
            new_file = folder / file.name
            prices.to_csv(new_file)
            provider = get_provider()
            info = request | {
                "downloaded_at": datetime.now().isoformat(timespec="seconds"),
                "provider": provider.name,
                "sha256": file_fingerprint(new_file),
            }
            if provider.name == "Yahoo Finance":
                import yfinance as yf

                info["yfinance_version"] = yf.__version__
            new_file.with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
            if file.exists():
                shutil.copy2(file, folder / backup)

        publish(file.parent, names, write)
    else:
        print(f"Using saved prices: {file.name} matches the requested tickers and dates")

    # Always read back from disk, so first and later runs use identical numbers.
    prices = pd.read_csv(file, index_col="Date", parse_dates=True)
    check_date_boundaries(prices, start, end)
    return prices[tickers]
