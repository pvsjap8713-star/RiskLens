"""Pluggable real market-data providers and dynamic trading-date helpers.

No synthetic or invented market data is ever produced here.
The default provider uses Yahoo Finance (for personal/educational use, cross-checked
against official NSE bhavcopy files). For a publicly hosted multi-user service, register
an authorised/licensed market-data API provider and select it with RISKLENS_DATA_PROVIDER.
"""

import os
import tempfile
from datetime import date, timedelta
from typing import Protocol

import pandas as pd


def _configure_yfinance_cache(yf) -> None:
    """Point yfinance's SQLite tz cache at a writable temp dir on serverless platforms."""
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        cache_dir = os.path.join(tempfile.gettempdir(), "py-yfinance")
        os.makedirs(cache_dir, exist_ok=True)
        setter = getattr(yf, "set_tz_cache_location", None)
        if callable(setter):
            setter(cache_dir)


class MarketDataProvider(Protocol):
    """Contract any real historical market-data provider must implement."""

    name: str

    def fetch_prices(self, tickers: list[str], start: str, end: str) -> pd.DataFrame:
        """Adjusted closing prices indexed by Date (start <= date < end)."""
        ...

    def fetch_history(self, ticker: str, start: str, end: str) -> pd.DataFrame:
        """Single-asset adjusted close with dividend and split columns."""
        ...


class YahooFinanceProvider:
    """Real adjusted closes via yfinance (personal/educational use only)."""

    name = "Yahoo Finance"

    def fetch_prices(self, tickers: list[str], start: str, end: str) -> pd.DataFrame:
        import yfinance as yf

        _configure_yfinance_cache(yf)
        raw = yf.download(
            tickers,
            start=start,
            end=end,
            auto_adjust=True,  # "Close" is then adjusted for splits and dividends
            progress=False,
        )
        if raw is None or raw.empty:
            raise ValueError("Download returned no data. Check internet and tickers.")

        prices = raw["Close"].reindex(columns=tickers)
        failed = prices.columns[prices.isna().all()].tolist()
        if failed:
            raise ValueError(f"No prices returned for: {failed}")

        prices.index.name = "Date"
        prices.columns.name = None
        return prices

    def fetch_history(self, ticker: str, start: str, end: str) -> pd.DataFrame:
        import yfinance as yf

        _configure_yfinance_cache(yf)
        raw = yf.download(
            ticker,
            start=start,
            end=end,
            auto_adjust=True,
            actions=True,
            progress=False,
            multi_level_index=False,
        )
        if raw is None or raw.empty or raw["Close"].isna().all():
            raise ValueError(f"{ticker.removesuffix('.NS')}: Yahoo returned no prices.")
        table = raw[["Close", "Dividends", "Stock Splits"]].copy()
        table.columns = ["close", "dividend", "split"]
        return table.rename_axis("Date")


PROVIDERS: dict[str, type[MarketDataProvider]] = {
    "yahoo": YahooFinanceProvider,
}


def get_provider(name: str | None = None) -> MarketDataProvider:
    """Return the configured real market-data provider (defaults to Yahoo Finance)."""
    chosen = (name or os.environ.get("RISKLENS_DATA_PROVIDER") or "yahoo").strip().lower()
    if chosen not in PROVIDERS:
        available = ", ".join(sorted(PROVIDERS))
        raise ValueError(
            f"Unsupported data provider '{chosen}'. Available providers: {available}. "
            "Register a licensed API adapter in risklens/data_provider.py to add another real feed."
        )
    return PROVIDERS[chosen]()


def latest_end_exclusive(today: date | None = None) -> str:
    """Exclusive end date covering all completed sessions strictly before today.

    Using today avoids incomplete intraday bars during NSE trading hours and satisfies
    the check that END_DATE is not in the future.
    """
    return (today or date.today()).isoformat()


def inclusive_to_exclusive_end(inclusive_date: str) -> str:
    """Convert an inclusive YYYY-MM-DD date to yfinance's exclusive end argument."""
    return (date.fromisoformat(inclusive_date) + timedelta(days=1)).isoformat()


def resolve_end_date(configured_end: str | None, today: date | None = None) -> str:
    """Use the configured exclusive end date if pinned, otherwise the latest completed day."""
    return configured_end if configured_end is not None else latest_end_exclusive(today)


def weekdays_behind(last_price_date: pd.Timestamp, today: date | None = None) -> int:
    """Count weekdays strictly after last_price_date and strictly before today."""
    current = pd.Timestamp(today or date.today())
    start = pd.Timestamp(last_price_date).normalize() + pd.Timedelta(days=1)
    end = current - pd.Timedelta(days=1)
    if start > end:
        return 0
    return int(len(pd.bdate_range(start, end)))
