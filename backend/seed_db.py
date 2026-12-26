"""Idempotent loader: seeds Neon Postgres from the local validated real dataset.

Reads only existing validated local files produced by Stage 1b/4 (zero synthetic data).
Atomically swaps `data_versions.is_active` inside a single transaction.

Usage:
    python -m backend.seed_db
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import connect, init_schema, upsert_verified_extreme_moves
from backend.serializers import serialize_backtest
from risklens import config, custom_data, dashboard
from risklens.clean_data import load_clean_prices, stage1_inputs


def _opt_float(val):
    return None if pd.isna(val) else float(val)


def _opt_str(val):
    return None if pd.isna(val) else str(val)


def seed() -> None:
    print("Initializing Neon Postgres schema ...")
    init_schema()

    inputs = stage1_inputs()
    prices = load_clean_prices(config.CLEAN_FILE, inputs)
    clean_meta = json.loads(config.CLEAN_FILE.with_suffix(".json").read_text(encoding="utf-8"))
    raw_meta = json.loads(config.RAW_FILE.with_suffix(".json").read_text(encoding="utf-8"))
    sha = clean_meta["sha256"]
    end_date = prices.index.max().strftime("%Y-%m-%d")
    version_id = f"v_{end_date.replace('-', '')}_{sha[:8]}"

    symbols = pd.read_csv(config.SYMBOLS_FILE)
    changes = pd.read_csv(config.SYMBOL_CHANGES_FILE)
    verified = pd.read_csv(config.VERIFIED_FILE)
    auto_verified = pd.read_csv(config.AUTO_VERIFIED_FILE) if config.AUTO_VERIFIED_FILE.exists() else pd.DataFrame()
    log = pd.read_csv(config.LOG_FILE) if config.LOG_FILE.exists() else pd.DataFrame()

    # Load and serialize the verified Stage 4 baseline backtest for the 5-asset portfolio.
    baseline_payload = None
    try:
        baseline = dashboard.load_baseline(config.STAGE4_FOLDER)
        baseline_payload = serialize_backtest(
            baseline,
            label="Stage 4 baseline (original 5-asset portfolio)",
            is_baseline=True,
            names=dashboard.display_names(list(config.TICKERS)),
            portfolio_value=config.PORTFOLIO_VALUE_INR,
        )
    except Exception as problem:
        print(f"Warning: could not pre-load Stage 4 baseline ({problem}); API will compute on demand.")

    with connect(unpooled=True) as conn:
        with conn.cursor() as cur:
            print(f"Upserting {len(symbols)} NSE symbols ...")
            cur.executemany(
                """
                INSERT INTO symbols (symbol, name, type, asset_class)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (symbol) DO UPDATE SET
                    name = EXCLUDED.name,
                    type = EXCLUDED.type,
                    asset_class = EXCLUDED.asset_class
                """,
                [(str(r.symbol), str(r.name), str(r.type), str(r.asset_class)) for r in symbols.itertuples()],
            )

            print(f"Upserting {len(changes)} symbol changes ...")
            cur.executemany(
                """
                INSERT INTO symbol_changes (old_symbol, new_symbol, change_date)
                VALUES (%s, %s, %s)
                ON CONFLICT (old_symbol, new_symbol, change_date) DO NOTHING
                """,
                [(str(r.old_symbol), str(r.new_symbol), str(r.date)) for r in changes.itertuples()],
            )

            def upsert_verified(frame: pd.DataFrame, origin: str) -> None:
                if frame.empty:
                    return
                cur.executemany(
                    """
                    INSERT INTO verified_closes (date, ticker, nse_close, nse_prev_close, issue, reason, source, origin)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (date, ticker, origin) DO UPDATE SET
                        nse_close = EXCLUDED.nse_close,
                        nse_prev_close = EXCLUDED.nse_prev_close,
                        issue = EXCLUDED.issue,
                        reason = EXCLUDED.reason,
                        source = EXCLUDED.source
                    """,
                    [
                        (
                            str(r.date),
                            str(r.ticker),
                            _opt_float(r.nse_close),
                            _opt_float(r.nse_prev_close),
                            _opt_str(r.issue),
                            _opt_str(r.reason),
                            _opt_str(r.source),
                            origin,
                        )
                        for r in frame.itertuples()
                    ],
                )

            upsert_verified(verified, "reference")
            upsert_verified(auto_verified, "auto")
            print(f"Upserted {len(verified)} reference + {len(auto_verified)} auto-verified NSE closes.")

            metadata = {
                "tickers": list(prices.columns),
                "display_names": {t: config.TICKERS.get(t, t) for t in prices.columns},
                "default_weights": config.WEIGHTS,
                "start": clean_meta["inputs"]["start"],
                "end_exclusive": clean_meta["inputs"]["end_exclusive"],
                "large_move_limit": clean_meta["inputs"]["large_move_limit"],
                "non_trading_dates": clean_meta["inputs"]["non_trading_dates"],
                "raw_downloaded_at": raw_meta.get("downloaded_at"),
                "yfinance_version": raw_meta.get("yfinance_version"),
                "source_note": "Yahoo Finance adjusted closes, cross-checked against official NSE bhavcopy files (personal/educational use).",
            }

            cur.execute(
                """
                INSERT INTO data_versions (
                    version_id, start_date, end_date, end_exclusive, provider,
                    row_count, change_count, sha256, metadata, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, FALSE)
                ON CONFLICT (version_id) DO UPDATE SET
                    start_date = EXCLUDED.start_date,
                    end_date = EXCLUDED.end_date,
                    end_exclusive = EXCLUDED.end_exclusive,
                    provider = EXCLUDED.provider,
                    row_count = EXCLUDED.row_count,
                    change_count = EXCLUDED.change_count,
                    sha256 = EXCLUDED.sha256,
                    metadata = EXCLUDED.metadata
                """,
                (
                    version_id,
                    prices.index.min().strftime("%Y-%m-%d"),
                    end_date,
                    clean_meta["inputs"]["end_exclusive"],
                    raw_meta.get("provider", "Yahoo Finance"),
                    len(prices),
                    len(log),
                    sha,
                    json.dumps(metadata),
                ),
            )

            # Refresh prices & cleaning log for this exact version_id cleanly inside transaction.
            cur.execute("DELETE FROM clean_prices WHERE version_id = %s", (version_id,))
            price_rows = [
                (version_id, dt.strftime("%Y-%m-%d"), ticker, float(val))
                for dt, row in prices.iterrows()
                for ticker, val in row.items()
            ]
            print(f"Loading {len(price_rows)} clean price rows for {version_id} ...")
            cur.executemany(
                "INSERT INTO clean_prices (version_id, date, ticker, adj_close) VALUES (%s, %s, %s, %s)",
                price_rows,
            )

            cur.execute("DELETE FROM cleaning_log WHERE version_id = %s", (version_id,))
            if not log.empty:
                cur.executemany(
                    """
                    INSERT INTO cleaning_log (version_id, date, ticker, issue, raw_price, clean_price, treatment, reason, source)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            version_id,
                            _opt_str(r.date),
                            _opt_str(r.ticker),
                            _opt_str(r.issue),
                            _opt_float(r.raw_price),
                            _opt_float(r.clean_price),
                            _opt_str(r.treatment),
                            _opt_str(r.reason),
                            _opt_str(r.source),
                        )
                        for r in log.itertuples()
                    ],
                )

            if baseline_payload is not None:
                cur.execute(
                    """
                    INSERT INTO baseline_backtest (version_id, payload)
                    VALUES (%s, %s::jsonb)
                    ON CONFLICT (version_id) DO UPDATE SET
                        payload = EXCLUDED.payload,
                        created_at = NOW()
                    """,
                    (version_id, json.dumps(baseline_payload)),
                )

            # Atomic activation (Stage 3.1 safe-swap semantics).
            cur.execute("UPDATE data_versions SET is_active = FALSE WHERE is_active = TRUE AND version_id <> %s", (version_id,))
            cur.execute("UPDATE data_versions SET is_active = TRUE WHERE version_id = %s", (version_id,))
        conn.commit()

    print(f"Seed complete! Active version: {version_id} ({len(prices)} dates, {prices.index.min():%Y-%m-%d} to {end_date}).")
    extreme_df = custom_data.load_verified_extreme_moves()
    if not extreme_df.empty:
        count = upsert_verified_extreme_moves(extreme_df)
        print(f"Upserted {count} verified extreme-move audit records.")


if __name__ == "__main__":
    seed()
