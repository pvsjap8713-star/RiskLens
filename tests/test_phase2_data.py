"""Phase 2 tests: dynamic real-data dates, provider registry, NSE auto-verify & symbol updater."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from risklens import cleaning, config, data_provider, nse_data
from risklens.clean_data import active_end_date, save_clean_prices, stage1_inputs


def test_dynamic_end_date_helpers():
    assert data_provider.latest_end_exclusive(date(2026, 12, 26)) == "2026-12-26"
    assert data_provider.inclusive_to_exclusive_end("2026-11-30") == "2026-12-01"
    assert data_provider.resolve_end_date("2026-12-01", date(2026, 12, 26)) == "2026-12-01"
    assert data_provider.resolve_end_date(None, date(2026, 12, 26)) == "2026-12-26"
    # Saturday Dec 26 after Thursday Dec 24 close -> only Friday Dec 25 is a weekday in between.
    assert data_provider.weekdays_behind(pd.Timestamp("2026-12-24"), date(2026, 12, 26)) == 1
    assert data_provider.weekdays_behind(pd.Timestamp("2026-11-30"), date(2026, 12, 26)) == 19
    assert data_provider.weekdays_behind(pd.Timestamp("2026-12-25"), date(2026, 12, 26)) == 0


def test_unknown_provider_is_rejected():
    assert data_provider.get_provider("yahoo").name == "Yahoo Finance"
    with pytest.raises(ValueError, match="Unsupported data provider"):
        data_provider.get_provider("not_a_provider")


def test_active_end_date_reuses_last_validated_snapshot(monkeypatch, tmp_path):
    clean = tmp_path / "clean.csv"
    monkeypatch.setattr(config, "END_DATE", None)
    monkeypatch.setattr(config, "CLEAN_FILE", clean)
    monkeypatch.setattr(config, "AUTO_VERIFIED_FILE", tmp_path / "auto.csv")
    monkeypatch.setattr(config, "RAW_FILE", tmp_path / "raw.csv")
    assert active_end_date() == data_provider.latest_end_exclusive()

    prices = pd.DataFrame({"A": [100.0, 101.0]}, index=pd.to_datetime(["2024-01-01", "2024-01-02"]))
    prices.index.name = "Date"
    save_clean_prices(prices, clean, stage1_inputs(end_exclusive="2026-12-01"))
    assert active_end_date() == "2026-12-01"


def test_classify_etf_maps_nse_underlying():
    assert nse_data.classify_etf("EQUITY") == "Equity"
    assert nse_data.classify_etf("GLOBAL INDICES") == "Equity"
    assert nse_data.classify_etf("COMMODITY") == "Precious metal"
    assert nse_data.classify_etf("DEBT") == "Debt or cash"
    assert nse_data.classify_etf("Hybrid") == "Hybrid"


def test_build_symbol_tables_cleans_self_loops_and_keeps_etf_class():
    equity = b"SYMBOL,NAME OF COMPANY, SERIES\nINFY,Infosys Limited,EQ\n"
    etf = (
        b"Symbol,Underlying Asset,SecurityName,ETF Underlying\n"
        b"GOLDBEES,Gold,NIPINDETFGOLDBEES,COMMODITY\n"
        b"HYBRIDETF,Nifty200 + G-Sec 50:50,HybridETF,Hybrid\n"
        b"LIQUIDBEES,Government Securities,LiquidBees,DEBT\n"
    )
    changes = (
        b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\n"
        b"Eternal,ZOMATO,ETERNAL,09-APR-2025\n"
        b"Loop Co,SAME,SAME,10-APR-2025\n"
        b"Old Co,AAA,BBB,01-JAN-2017\n"
    )
    symbols, change_table = nse_data.build_symbol_tables(equity, etf, changes, since="2018-01-01")
    classes = symbols.set_index("symbol")["asset_class"].to_dict()
    assert classes == {"INFY": "Equity", "GOLDBEES": "Precious metal", "HYBRIDETF": "Hybrid", "LIQUIDBEES": "Debt or cash"}
    assert change_table[["old_symbol", "new_symbol"]].values.tolist() == [["ZOMATO", "ETERNAL"]]


def test_official_closes_or_none_returns_none_on_404(monkeypatch, tmp_path):
    class Response404:
        status_code = 404

        def raise_for_status(self):
            raise AssertionError("should not raise on 404")

    monkeypatch.setattr(config, "NSE_FOLDER", tmp_path)
    monkeypatch.setattr(nse_data.requests, "get", lambda *a, **k: Response404())
    assert nse_data.official_closes_or_none(pd.Timestamp("2026-12-25")) is None
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(nse_data.NseUnavailable, match="No official NSE file"):
        nse_data.official_closes(pd.Timestamp("2026-12-25"))


def test_auto_verify_repairs_missing_and_detects_holiday_without_touching_extremes(monkeypatch):
    dates = pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-25"])
    raw = pd.DataFrame({
        "A.NS": [100.0, np.nan, 102.0, 103.0, 104.0, 104.0],
        "B.NS": [50.0, 50.5, 51.0, 51.5, 52.0, 52.0],
    }, index=dates)
    existing = pd.DataFrame({
        "date": [pd.Timestamp("2026-11-08")], "ticker": ["A.NS"],
        "nse_close": [100.0], "nse_prev_close": [99.0],
        "issue": ["session_missing"], "reason": ["old"], "source": ["https://nsearchives.nseindia.com/x"],
    })
    tables = {
        pd.Timestamp("2026-12-18"): pd.DataFrame({"close": [101.0, 50.5], "previous_close": [100.0, 50.0]}, index=["A", "B"]),
        pd.Timestamp("2026-12-24"): pd.DataFrame({"close": [105.0, 52.5], "previous_close": [104.0, 52.0]}, index=["A", "B"]),
        pd.Timestamp("2026-12-25"): None,  # Christmas holiday
    }
    monkeypatch.setattr(nse_data, "official_closes_or_none", lambda day: tables.get(day))
    auto_df, holidays, warnings = cleaning.auto_verify_with_nse(
        raw, existing, {}, large_move_limit=0.20, end_exclusive="2026-12-26"
    )
    assert warnings == []
    assert "2026-12-25" in holidays
    # 2026-12-18 repairs missing A.NS; 2026-12-24 adds missed weekday session for both A.NS and B.NS.
    assert set(zip(auto_df["date"].dt.strftime("%Y-%m-%d"), auto_df["ticker"])) == {
        ("2026-12-18", "A.NS"),
        ("2026-12-24", "A.NS"),
        ("2026-12-24", "B.NS"),
    }
    cleaned = cleaning.clean_prices(
        raw, pd.concat([existing, auto_df], ignore_index=True), holidays, 0.20, max_date=pd.Timestamp("2026-12-25")
    )
    assert cleaned.unresolved.empty
    assert cleaned.prices.loc[pd.Timestamp("2026-12-18"), "A.NS"] == pytest.approx(101.0)
    assert pd.Timestamp("2026-12-25") not in cleaned.prices.index
    assert pd.Timestamp("2026-12-24") in cleaned.prices.index


def test_auto_verify_leaves_extreme_move_unresolved(monkeypatch):
    dates = pd.to_datetime(["2026-12-17", "2026-12-18"])
    raw = pd.DataFrame({"A.NS": [100.0, np.nan]}, index=dates)
    existing = pd.DataFrame(columns=cleaning.VERIFIED_COLUMNS)
    nse_table = pd.DataFrame({"close": [65.0], "previous_close": [100.0]}, index=["A"])
    monkeypatch.setattr(nse_data, "official_closes_or_none", lambda _: nse_table)
    auto_df, holidays, _ = cleaning.auto_verify_with_nse(
        raw, existing, {}, large_move_limit=0.20, end_exclusive="2026-12-19"
    )
    assert auto_df.empty and holidays == {}


def test_official_closes_survives_readonly_cache_dir(monkeypatch, tmp_path):
    class OkZip:
        status_code = 200
        content = b"fake"

        def raise_for_status(self):
            pass

    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.setattr(config, "NSE_FOLDER", tmp_path)
    monkeypatch.setattr(nse_data.requests, "get", lambda *a, **k: OkZip())
    monkeypatch.setattr(
        nse_data,
        "read_daily_file",
        lambda _: pd.DataFrame({"symbol": ["INFY"], "close": [1500.0], "previous_close": [1490.0]}),
    )

    def raise_readonly(self, *a, **k):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(nse_data.Path, "mkdir", raise_readonly)
    table = nse_data.official_closes_or_none(pd.Timestamp("2026-12-18"))
    assert table is not None and float(table.loc["INFY", "close"]) == 1500.0


def test_db_json_safe_converts_nan_inf_and_timestamps():
    import json
    from backend.db import _json_safe

    cleaned = _json_safe([
        {
            "date": pd.Timestamp("2025-03-18"),
            "yahoo_price": float("nan"),
            "price_used": float("inf"),
            "ok": np.float64(123.5),
            "count": np.int64(2),
        }
    ])
    encoded = json.dumps(cleaned, allow_nan=False)
    assert json.loads(encoded) == [
        {"date": "2025-03-18", "yahoo_price": None, "price_used": None, "ok": 123.5, "count": 2}
    ]
