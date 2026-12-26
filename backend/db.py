"""Neon Postgres data access for RiskLens v2.

Uses DATABASE_URL (pooled) at runtime and DATABASE_URL_UNPOOLED for migrations/seeding.
Never falls back to synthetic data; raises clear errors if storage is unavailable or empty.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pandas as pd
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"

# Load local .env.local during local CLI/dev runs without overwriting Vercel runtime env vars.
_env_local = ROOT_DIR / ".env.local"
if _env_local.exists():
    load_dotenv(_env_local, override=False)


class DatabaseUnavailable(RuntimeError):
    """Raised when Neon Postgres is unconfigured or has no active dataset."""


def get_dsn(*, unpooled: bool = False) -> str:
    if unpooled:
        dsn = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    else:
        dsn = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not dsn:
        raise DatabaseUnavailable("DATABASE_URL is not configured.")
    return dsn


@contextmanager
def connect(*, unpooled: bool = False) -> Iterator[psycopg.Connection[Any]]:
    dsn = get_dsn(unpooled=unpooled)
    kwargs: dict[str, Any] = {"row_factory": dict_row, "connect_timeout": 10}
    # Optional override only when a local ISP/router DNS refuses *.aws.neon.tech; TLS still verifies hostname.
    hostaddr = os.environ.get("DB_HOSTADDR", "").strip()
    if hostaddr:
        kwargs["hostaddr"] = hostaddr
    with psycopg.connect(dsn, **kwargs) as conn:
        yield conn


def init_schema() -> None:
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    with connect(unpooled=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()


def get_active_version() -> dict[str, Any]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT version_id, start_date, end_date, end_exclusive, provider,
                       row_count, change_count, sha256, metadata, created_at
                FROM data_versions
                WHERE is_active = TRUE
                ORDER BY created_at DESC
                LIMIT 1
                """
            )
            row = cur.fetchone()
    if not row:
        raise DatabaseUnavailable("No active RiskLens dataset found in Postgres. Run backend/seed_db.py.")
    return row


def load_core_prices(version_id: str) -> pd.DataFrame:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT date, ticker, adj_close
                FROM clean_prices
                WHERE version_id = %s
                ORDER BY date ASC, ticker ASC
                """,
                (version_id,),
            )
            rows = cur.fetchall()
    if not rows:
        raise DatabaseUnavailable(f"Dataset version '{version_id}' has no clean prices.")
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    wide = frame.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    wide.index.name = "Date"
    wide.columns.name = None
    return wide


def load_cleaning_log(version_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT date, ticker, issue, raw_price, clean_price, treatment, reason, source
                FROM cleaning_log
                WHERE version_id = %s
                ORDER BY date ASC NULLS FIRST, id ASC
                """,
                (version_id,),
            )
            rows = cur.fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append({
            "date": row["date"].isoformat() if row["date"] else None,
            "ticker": row["ticker"],
            "issue": row["issue"],
            "raw_price": row["raw_price"],
            "clean_price": row["clean_price"],
            "treatment": row["treatment"],
            "reason": row["reason"],
            "source": row["source"],
        })
    return out


def search_symbols(query: str, limit: int = 30) -> list[dict[str, Any]]:
    term = query.strip()
    limit = max(1, min(limit, 100))
    with connect() as conn:
        with conn.cursor() as cur:
            if not term:
                cur.execute(
                    """
                    SELECT symbol, name, type, asset_class
                    FROM symbols
                    ORDER BY CASE WHEN symbol IN ('HDFCBANK','TCS','RELIANCE','SUNPHARMA','GOLDBEES','INFY','NIFTYBEES','ICICIBANK','ITC','SBIN') THEN 0 ELSE 1 END,
                             symbol ASC
                    LIMIT %s
                    """,
                    (limit,),
                )
            else:
                pattern = f"%{term}%"
                prefix = f"{term}%"
                cur.execute(
                    """
                    SELECT symbol, name, type, asset_class
                    FROM symbols
                    WHERE symbol ILIKE %s OR name ILIKE %s
                    ORDER BY CASE
                        WHEN UPPER(symbol) = UPPER(%s) THEN 0
                        WHEN symbol ILIKE %s THEN 1
                        WHEN name ILIKE %s THEN 2
                        ELSE 3
                    END,
                    symbol ASC
                    LIMIT %s
                    """,
                    (pattern, pattern, term, prefix, prefix, limit),
                )
            rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_symbol_info(tickers: list[str]) -> dict[str, dict[str, str]]:
    clean = [t.removesuffix(".NS") for t in tickers]
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT symbol, name, type, asset_class
                FROM symbols
                WHERE symbol = ANY(%s)
                """,
                (clean,),
            )
            rows = cur.fetchall()
    return {
        f"{r['symbol']}.NS": {
            "symbol": r["symbol"],
            "name": r["name"],
            "type": r["type"],
            "asset_class": r["asset_class"],
        }
        for r in rows
    }


def get_cached_custom_assets(version_id: str, tickers: list[str]) -> dict[str, dict[str, Any]]:
    if not tickers:
        return {}
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT ticker, checked, warnings, log, series
                FROM custom_asset_cache
                WHERE version_id = %s AND ticker = ANY(%s)
                """,
                (version_id, tickers),
            )
            rows = cur.fetchall()
    return {row["ticker"]: dict(row) for row in rows}


def _json_safe(value: Any) -> Any:
    """Convert NaN/Inf/Timestamps/NumPy scalars into strict RFC 8259 JSON for Postgres JSONB."""
    import math

    if value is None:
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        return None if not math.isfinite(value) else value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        return _json_safe(value.item())
    return value


def save_custom_asset(
    version_id: str,
    ticker: str,
    checked: str,
    warnings: list[str],
    log: list[dict[str, Any]],
    series: pd.Series,
) -> None:
    payload = {idx.strftime("%Y-%m-%d"): float(val) for idx, val in series.dropna().items()}
    safe_warnings = _json_safe(warnings)
    safe_log = _json_safe(log)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO custom_asset_cache (version_id, ticker, checked, warnings, log, series, updated_at)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, NOW())
                ON CONFLICT (version_id, ticker) DO UPDATE SET
                    checked = EXCLUDED.checked,
                    warnings = EXCLUDED.warnings,
                    log = EXCLUDED.log,
                    series = EXCLUDED.series,
                    updated_at = NOW()
                """,
                (
                    version_id,
                    ticker,
                    checked,
                    json.dumps(safe_warnings, allow_nan=False),
                    json.dumps(safe_log, allow_nan=False, default=str),
                    json.dumps(payload, allow_nan=False),
                ),
            )
        conn.commit()


def get_cached_response(cache_key: str) -> dict[str, Any] | None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT payload FROM computed_cache WHERE cache_key = %s", (cache_key,))
            row = cur.fetchone()
    return row["payload"] if row else None


def save_cached_response(cache_key: str, version_id: str, endpoint: str, payload: dict[str, Any]) -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO computed_cache (cache_key, version_id, endpoint, payload)
                VALUES (%s, %s, %s, %s::jsonb)
                ON CONFLICT (cache_key) DO UPDATE SET
                    payload = EXCLUDED.payload,
                    created_at = NOW()
                """,
                (cache_key, version_id, endpoint, json.dumps(payload)),
            )
        conn.commit()


def get_baseline_backtest(version_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT payload FROM baseline_backtest WHERE version_id = %s", (version_id,))
            row = cur.fetchone()
    return row["payload"] if row else None


def save_baseline_backtest(version_id: str, payload: dict[str, Any]) -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO baseline_backtest (version_id, payload)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (version_id) DO UPDATE SET
                    payload = EXCLUDED.payload,
                    created_at = NOW()
                """,
                (version_id, json.dumps(payload)),
            )
        conn.commit()


def load_verified_extreme_moves() -> list[dict[str, Any]]:
    """Read audited extreme-move reviews from Postgres (empty list if table not yet seeded)."""
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ticker, date, recorded_return, nse_close, nse_prev_close,
                           source, verification_result, corporate_action_assessment, notes, reviewed_at
                    FROM verified_extreme_moves
                    ORDER BY ticker ASC, date ASC
                    """
                )
                rows = cur.fetchall()
    except psycopg.errors.UndefinedTable:
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append({
            "ticker": row["ticker"],
            "date": row["date"].isoformat(),
            "recorded_return": float(row["recorded_return"]),
            "nse_close": row["nse_close"],
            "nse_prev_close": row["nse_prev_close"],
            "source": row["source"],
            "verification_result": row["verification_result"],
            "corporate_action_assessment": row["corporate_action_assessment"],
            "notes": row["notes"],
            "reviewed_at": row["reviewed_at"].isoformat(),
        })
    return out


def upsert_verified_extreme_moves(frame: pd.DataFrame) -> int:
    if frame.empty:
        return 0
    with connect(unpooled=True) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO verified_extreme_moves (
                    ticker, date, recorded_return, nse_close, nse_prev_close,
                    source, verification_result, corporate_action_assessment, notes, reviewed_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (ticker, date) DO UPDATE SET
                    recorded_return = EXCLUDED.recorded_return,
                    nse_close = EXCLUDED.nse_close,
                    nse_prev_close = EXCLUDED.nse_prev_close,
                    source = EXCLUDED.source,
                    verification_result = EXCLUDED.verification_result,
                    corporate_action_assessment = EXCLUDED.corporate_action_assessment,
                    notes = EXCLUDED.notes,
                    reviewed_at = EXCLUDED.reviewed_at
                """,
                [
                    (
                        str(r.ticker),
                        str(r.date),
                        float(r.recorded_return),
                        None if r.nse_close in ("", None) or pd.isna(r.nse_close) else float(r.nse_close),
                        None if r.nse_prev_close in ("", None) or pd.isna(r.nse_prev_close) else float(r.nse_prev_close),
                        str(r.source),
                        str(r.verification_result),
                        str(r.corporate_action_assessment),
                        str(r.notes),
                        str(r.reviewed_at),
                    )
                    for r in frame.itertuples()
                ],
            )
        conn.commit()
    return len(frame)
