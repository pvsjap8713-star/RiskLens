"""Official NSE information: the list of symbols, old symbols, and daily closing files."""

import io
import os
import re
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests

from risklens import config
from risklens.outputs import replace_files

NEW_FORMAT_FROM = pd.Timestamp("2024-07-08")  # NSE changed its daily file on this date
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RiskLens educational project"}
EQUITY_LIST_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
ETF_LIST_URL = "https://nsearchives.nseindia.com/content/equities/eq_etfseclist.csv"
SYMBOL_CHANGE_URL = "https://nsearchives.nseindia.com/content/equities/symbolchange.csv"


class NseUnavailable(Exception):
    """The official file could not be read, so nothing can be confirmed."""


@lru_cache(maxsize=1)
def symbol_list() -> pd.DataFrame:
    """NSE stocks and ETFs: name, type and asset class, indexed by symbol."""
    # keep_default_na=False, so that a symbol or name such as "NA" stays text.
    return pd.read_csv(config.SYMBOLS_FILE, keep_default_na=False).set_index("symbol")


def clean_symbol(text: str | None) -> str:
    """' infy.ns ' -> 'INFY'. Stops on text that cannot be an NSE symbol."""
    symbol = (text or "").strip().upper().removesuffix(".NS")
    if not re.fullmatch(r"[A-Z0-9&-]{1,20}", symbol):
        raise ValueError(f"'{text}' is not a valid NSE symbol. Examples: INFY, M&M, NIFTYBEES.")
    return symbol


@lru_cache(maxsize=1)
def symbol_changes() -> pd.DataFrame:
    return pd.read_csv(config.SYMBOL_CHANGES_FILE, parse_dates=["date"], keep_default_na=False)


@lru_cache(maxsize=1)
def former_symbols() -> dict[str, list[str]]:
    """Current symbol -> the symbols it replaced since 2018, e.g. ETERNAL -> [ZOMATO]."""
    result: dict[str, list[str]] = {}
    for change in symbol_changes().itertuples():
        result.setdefault(change.new_symbol, []).append(change.old_symbol)
    return result


def symbol_on(symbol: str, day: pd.Timestamp) -> str:
    """The symbol a company used on an earlier date, e.g. ETERNAL was ZOMATO until April 2025."""
    changes = symbol_changes().sort_values("date", ascending=False)
    for change in changes[changes["date"] > day].itertuples():
        if change.new_symbol == symbol:
            symbol = change.old_symbol
    return symbol


def daily_file_url(day: pd.Timestamp) -> str:
    if day >= NEW_FORMAT_FROM:
        return f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    month, stamp = f"{day:%b}".upper(), f"{day:%d%b%Y}".upper()
    return f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{day:%Y}/{month}/cm{stamp}bhav.csv.zip"


def read_daily_file(content: bytes) -> pd.DataFrame:
    """Keep the closing prices of ordinary shares and ETFs from an NSE daily file."""
    archive = zipfile.ZipFile(io.BytesIO(content))
    table = pd.read_csv(archive.open(archive.namelist()[0]), keep_default_na=False).rename(columns={
        "SYMBOL": "symbol", "SERIES": "series", "CLOSE": "close", "PREVCLOSE": "previous_close",
        "TckrSymb": "symbol", "SctySrs": "series", "ClsPric": "close", "PrvsClsgPric": "previous_close",
    })
    table = table[table["series"].isin(["EQ", "BE", "BZ"])]
    table = table.sort_values("series", key=lambda s: s.map({"EQ": 0, "BE": 1, "BZ": 2})).drop_duplicates("symbol")
    return table[["symbol", "close", "previous_close"]].astype({"close": float, "previous_close": float})


def _nse_cache_file(day: pd.Timestamp) -> Path:
    """Use config.NSE_FOLDER locally; use /tmp on read-only serverless runtimes like Vercel."""
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return Path(tempfile.gettempdir()) / "risklens_nse" / f"{day:%Y%m%d}.csv"
    return config.NSE_FOLDER / f"{day:%Y%m%d}.csv"


def official_closes_or_none(day: pd.Timestamp) -> pd.DataFrame | None:
    """Official close and previous close, or None if NSE returned 404 (non-trading day)."""
    file: Path = _nse_cache_file(day)
    if file.exists():
        return pd.read_csv(file, keep_default_na=False).set_index("symbol")
    try:
        answer = requests.get(daily_file_url(day), headers=HEADERS, timeout=20)
        if getattr(answer, "status_code", None) == 404:
            return None
        answer.raise_for_status()
        table = read_daily_file(answer.content)
    except (requests.RequestException, zipfile.BadZipFile, KeyError, ValueError) as problem:
        raise NseUnavailable(f"The official NSE file for {day:%d %b %Y} could not be read") from problem
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temporary = file.with_suffix(".part")
        table.to_csv(temporary, index=False)
        temporary.replace(file)
    except OSError:
        # Read-only deployment filesystem: keep the verified in-memory frame without failing.
        return table.set_index("symbol")
    return pd.read_csv(file, keep_default_na=False).set_index("symbol")


def official_closes(day: pd.Timestamp) -> pd.DataFrame:
    """Official close and previous close of every symbol. Each day is downloaded once."""
    table = official_closes_or_none(day)
    if table is None:
        raise NseUnavailable(f"No official NSE file exists for {day:%d %b %Y}")
    return table


def classify_etf(underlying: str) -> str:
    """Map NSE's 'ETF Underlying' label to RiskLens's stress-scenario asset classes."""
    label = (underlying or "").strip().upper()
    if label == "DEBT":
        return "Debt or cash"
    if label == "COMMODITY":
        return "Precious metal"
    if label == "HYBRID":
        return "Hybrid"
    return "Equity"


def build_symbol_tables(
    equity_content: bytes, etf_content: bytes, change_content: bytes, since: str = config.START_DATE
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse NSE's official equity, ETF and symbol-change CSV files into clean reference tables."""
    equities = pd.read_csv(io.BytesIO(equity_content), keep_default_na=False)
    equities.columns = equities.columns.str.strip()
    stocks = pd.DataFrame({
        "symbol": equities["SYMBOL"].str.strip(),
        "name": equities["NAME OF COMPANY"].str.strip(),
        "type": "Stock",
        "asset_class": "Equity",
    })

    etf_raw = pd.read_csv(io.BytesIO(etf_content), keep_default_na=False)
    etf_raw.columns = etf_raw.columns.str.strip()
    etfs = pd.DataFrame({
        "symbol": etf_raw["Symbol"].str.strip(),
        "name": etf_raw["Underlying Asset"].str.strip().where(
            etf_raw["Underlying Asset"].str.strip() != "", etf_raw["SecurityName"].str.strip()
        ),
        "type": "ETF",
        "asset_class": etf_raw["ETF Underlying"].map(classify_etf),
    })

    symbols = (
        pd.concat([stocks, etfs], ignore_index=True)
        .query("symbol != ''")
        .drop_duplicates("symbol", keep="last")
        .sort_values("symbol", ignore_index=True)
    )

    changes_raw = pd.read_csv(io.BytesIO(change_content), keep_default_na=False)
    changes_raw.columns = changes_raw.columns.str.strip()
    changes = pd.DataFrame({
        "old_symbol": changes_raw["OLD SYMBOL"].str.strip(),
        "new_symbol": changes_raw["NEW SYMBOL"].str.strip(),
        "date": pd.to_datetime(changes_raw["EFFECTIVE DATE"].str.strip(), format="%d-%b-%Y"),
    })
    changes = (
        changes[
            (changes["date"] >= pd.Timestamp(since))
            & (changes["old_symbol"] != "")
            & (changes["new_symbol"] != "")
            & (changes["old_symbol"] != changes["new_symbol"])
        ]
        .drop_duplicates(["old_symbol", "new_symbol", "date"])
        .sort_values(["date", "new_symbol"], ignore_index=True)
    )
    return symbols, changes


def update_symbol_reference(
    symbols_file: Path | None = None, changes_file: Path | None = None
) -> tuple[int, int]:
    """Download fresh official NSE symbol and symbol-change lists and replace them safely."""
    symbols_file = symbols_file or config.SYMBOLS_FILE
    changes_file = changes_file or config.SYMBOL_CHANGES_FILE
    try:
        equity_bytes = requests.get(EQUITY_LIST_URL, headers=HEADERS, timeout=30)
        equity_bytes.raise_for_status()
        etf_bytes = requests.get(ETF_LIST_URL, headers=HEADERS, timeout=30)
        etf_bytes.raise_for_status()
        change_bytes = requests.get(SYMBOL_CHANGE_URL, headers=HEADERS, timeout=30)
        change_bytes.raise_for_status()
        symbols, changes = build_symbol_tables(equity_bytes.content, etf_bytes.content, change_bytes.content)
    except (requests.RequestException, KeyError, ValueError) as problem:
        raise NseUnavailable(f"Could not refresh NSE symbol reference files: {problem}") from problem

    def write(folder: Path) -> dict[str, Path]:
        symbols.to_csv(folder / symbols_file.name, index=False)
        changes.to_csv(folder / changes_file.name, index=False, date_format="%Y-%m-%d")
        return {symbols_file.name: symbols_file, changes_file.name: changes_file}

    replace_files(symbols_file.parent, write)
    symbol_list.cache_clear()
    symbol_changes.cache_clear()
    former_symbols.cache_clear()
    return len(symbols), len(changes)
