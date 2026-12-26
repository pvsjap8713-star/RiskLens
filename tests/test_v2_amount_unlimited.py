"""Comprehensive tests for RiskLens v2 unlimited-style holdings (1..100+) and Amount-Wise mode.

Uses deterministic in-memory price fixtures (no network calls required) and validates:
- 1, 4, 10, 50, and 100-stock portfolios
- Practical server capacity guard (>150 assets -> 422)
- Percent mode, Amount mode, mode-switching parity, rupee VaR/ES/stress scaling
- Negative / zero / NaN / Inf / invalid ticker / bad weight / insufficient history rejections
- Payload compactness for 100 holdings (< 4.5 MB Vercel limit) & latency
- Strict baseline backtest isolation
"""

import json
import math
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import db
from backend import main as api_main
from risklens import config


def _make_synthetic_panel(n_assets: int, n_days: int = 2340) -> tuple[pd.DataFrame, dict[str, dict[str, str]]]:
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2018-01-01", periods=n_days)
    tickers = ["HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS"] + [
        f"STK{i:03d}.NS" for i in range(1, max(1, n_assets - 3))
    ]
    tickers = tickers[:n_assets]
    data = {}
    symbols = {}
    market = rng.normal(0.0004, 0.008, size=n_days)
    for idx, tk in enumerate(tickers):
        idio = rng.normal(0.0001 * (idx % 5), 0.009 + 0.001 * (idx % 6), size=n_days)
        rets = np.clip(market * (0.6 + 0.1 * (idx % 4)) + idio, -0.15, 0.15)
        prices = 100.0 * np.cumprod(1.0 + rets)
        data[tk] = prices
        sym = tk.removesuffix(".NS")
        symbols[tk] = {"symbol": sym, "name": f"Company {sym}", "type": "Stock", "asset_class": "Equity"}
    frame = pd.DataFrame(data, index=dates)
    frame.index.name = "Date"
    return frame, symbols


@pytest.fixture
def mock_v2_db(monkeypatch):
    """Patch Postgres calls inside backend.main for deterministic offline API tests."""
    panel, sym_info = _make_synthetic_panel(160, n_days=2340)
    core_cols = ["HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS"]
    version = {
        "version_id": "v_test",
        "start_date": panel.index[0].date(),
        "end_date": panel.index[-1].date(),
        "end_exclusive": (panel.index[-1] + pd.Timedelta(days=1)).date(),
        "provider": "TestFixture",
        "row_count": len(panel),
        "change_count": 0,
        "sha256": "abc123",
        "metadata": {},
    }
    monkeypatch.setattr(db, "get_active_version", lambda: version)
    monkeypatch.setattr(db, "load_core_prices", lambda vid: panel[core_cols].copy())
    monkeypatch.setattr(db, "load_cleaning_log", lambda vid: [])
    monkeypatch.setattr(db, "get_symbol_info", lambda tks: {t: sym_info[t] for t in tks if t in sym_info})
    monkeypatch.setattr(
        db,
        "get_cached_custom_assets",
        lambda vid, tks: {
            t: {
                "ticker": t,
                "checked": "Automatic checks",
                "warnings": [],
                "log": [],
                "series": {dt.strftime("%Y-%m-%d"): float(v) for dt, v in panel[t].items()},
            }
            for t in tks
            if t in panel.columns
        },
    )
    monkeypatch.setattr(db, "get_cached_response", lambda key: None)
    monkeypatch.setattr(db, "save_cached_response", lambda *a, **k: None)
    monkeypatch.setattr(db, "get_baseline_backtest", lambda vid: None)
    monkeypatch.setattr(db, "save_baseline_backtest", lambda *a, **k: None)
    monkeypatch.setattr(db, "load_verified_extreme_moves", lambda: [])
    return TestClient(api_main.app), panel, list(sym_info.keys())


def test_amount_mode_4_stock_exact_example_and_mode_parity(mock_v2_db):
    client, panel, _ = mock_v2_db
    # Mode B: Amount-wise ₹4,000 + ₹3,000 + ₹2,000 + ₹1,000 = ₹10,000
    r_amt = client.post(
        "/api/v1/portfolio/analyse",
        json={
            "mode": "amount",
            "amounts": {"HDFCBANK.NS": 4000, "RELIANCE.NS": 3000, "TCS.NS": 2000, "INFY.NS": 1000},
            "riskFreeRate": 0.065,
        },
    )
    assert r_amt.status_code == 200, r_amt.text
    amt = r_amt.json()

    # Mode A: Percentage 40/30/20/10 at ₹10,000
    r_pct = client.post(
        "/api/v1/portfolio/analyse",
        json={
            "mode": "percent",
            "weights": {"HDFCBANK.NS": 40, "RELIANCE.NS": 30, "TCS.NS": 20, "INFY.NS": 10},
            "portfolioValueInr": 10000,
            "riskFreeRate": 0.065,
        },
    )
    assert r_pct.status_code == 200, r_pct.text
    pct = r_pct.json()

    assert amt["meta"]["portfolioValueInr"] == pytest.approx(10000.0)
    assert amt["meta"]["isDefaultPortfolio"] is False
    weights_map = {h["ticker"]: h["weight"] for h in amt["holdings"]}
    assert weights_map == pytest.approx(
        {"HDFCBANK.NS": 0.4, "RELIANCE.NS": 0.3, "TCS.NS": 0.2, "INFY.NS": 0.1}
    )

    # Mode parity: exact match between percent & amount modes.
    for key in ("annualisedReturn", "annualisedVolatility", "maxDrawdown", "var99Historical", "var99HistoricalInr", "es99Historical", "es99HistoricalInr"):
        assert amt["headline"][key] == pytest.approx(pct["headline"][key], rel=1e-9, abs=1e-9)

    # Independent hand calculation of daily returns, vol, Historical 99% VaR & ES (252d) in % and INR.
    rets = panel[["HDFCBANK.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS"]].pct_change().iloc[1:]
    w = np.array([0.4, 0.3, 0.2, 0.1])
    port = rets.to_numpy() @ w
    cov = np.cov(rets.to_numpy(), rowvar=False, ddof=1) * 252
    indep_vol = float(np.sqrt(w @ cov @ w))
    assert amt["headline"]["annualisedVolatility"] == pytest.approx(indep_vol, rel=1e-9)

    tail = port[-252:]
    indep_var99 = float(-np.quantile(tail, 0.01, method="linear"))
    indep_es99 = float(-tail[tail <= -indep_var99].mean())
    assert amt["headline"]["var99Historical"] == pytest.approx(indep_var99, rel=1e-9)
    assert amt["headline"]["var99HistoricalInr"] == pytest.approx(indep_var99 * 10000.0, rel=1e-9)
    assert amt["headline"]["es99Historical"] == pytest.approx(indep_es99, rel=1e-9)
    assert amt["headline"]["es99HistoricalInr"] == pytest.approx(indep_es99 * 10000.0, rel=1e-9)

    # Stress loss scaling in INR matches portfolioValueInr * scenarioReturn.
    for s in amt["stress"]["scenarios"]:
        assert s["portfolioInr"] == pytest.approx(s["portfolioReturn"] * 10000.0, rel=1e-9)

    # Concentration HHI = 0.4^2 + 0.3^2 + 0.2^2 + 0.1^2 = 0.30
    assert amt["concentration"]["hhiWeight"] == pytest.approx(0.30, rel=1e-9)
    assert amt["concentration"]["effectiveNWeight"] == pytest.approx(1 / 0.30, rel=1e-9)


def test_single_stock_portfolio(mock_v2_db):
    client, _, _ = mock_v2_db
    r = client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"INFY.NS": 25000}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["meta"]["holdingCount"] == 1
    assert body["meta"]["portfolioValueInr"] == pytest.approx(25000.0)
    assert body["concentration"]["hhiWeight"] == pytest.approx(1.0)
    assert body["concentration"]["label"] == "Concentrated"
    assert body["riskContributions"][0]["shareOfRisk"] == pytest.approx(1.0)
    # Single stock -> average_correlation cleanly None (no NaN)
    assert all(reg["average_correlation"] is None for reg in body["stress"]["regimes"])


@pytest.mark.parametrize("n_stocks", [10, 50, 100])
def test_large_portfolios_10_50_100_accurate_and_compact(mock_v2_db, n_stocks):
    client, _, all_tickers = mock_v2_db
    chosen = all_tickers[:n_stocks]
    amounts = {tk: 1000.0 for tk in chosen}
    t0 = time.perf_counter()
    r = client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": amounts})
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["meta"]["holdingCount"] == n_stocks
    assert body["meta"]["portfolioValueInr"] == pytest.approx(1000.0 * n_stocks)
    assert sum(h["weight"] for h in body["holdings"]) == pytest.approx(1.0, abs=1e-9)
    assert sum(rc["shareOfRisk"] for rc in body["riskContributions"]) == pytest.approx(1.0, abs=1e-6)
    assert len(r.content) < 4_500_000, f"Payload too large for Vercel cap: {len(r.content)} bytes"
    assert elapsed < 10.0, f"{n_stocks}-stock analysis too slow: {elapsed:.2f}s"
    if n_stocks > 15:
        assert body["correlation"]["isTruncated"] is True
        assert len(body["correlation"]["labels"]) == 15
        assert body["correlation"]["fullCount"] == n_stocks
    if n_stocks > 25:
        assert any("Large portfolio" in w for w in body["meta"]["warnings"])


def test_exceeding_server_capacity_returns_422(mock_v2_db):
    client, _, all_tickers = mock_v2_db
    amounts = {tk: 100.0 for tk in all_tickers[:151]}
    r = client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": amounts})
    assert r.status_code == 422
    assert "capacity" in r.json()["detail"].lower()


def test_validation_guards_amount_and_percent(mock_v2_db):
    client, _, _ = mock_v2_db
    # Zero total
    assert client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"INFY.NS": 0}}).status_code == 422
    # Negative amount
    assert client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"INFY.NS": -500, "TCS.NS": 1000}}).status_code == 422
    # Non-finite string/raw check via Pydantic/JSON rejection
    raw_nan = '{"mode":"amount","amounts":{"INFY.NS":NaN}}'
    assert client.post("/api/v1/portfolio/analyse", content=raw_nan, headers={"Content-Type": "application/json"}).status_code == 422
    # Unsupported ticker
    assert client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"FAKECO.NS": 1000}}).status_code == 422
    # Non-.NS ticker
    assert client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"AAPL": 1000}}).status_code == 422
    # Incorrect percentage sum
    assert client.post("/api/v1/portfolio/analyse", json={"mode": "percent", "weights": {"INFY.NS": 40, "TCS.NS": 40}}).status_code == 422


def test_insufficient_history_blocks_calculation(monkeypatch, mock_v2_db):
    client, panel, _ = mock_v2_db
    short = panel[["HDFCBANK.NS", "INFY.NS"]].tail(200)
    monkeypatch.setattr(db, "load_core_prices", lambda vid: short)
    r = client.post("/api/v1/portfolio/analyse", json={"mode": "amount", "amounts": {"HDFCBANK.NS": 5000, "INFY.NS": 5000}})
    assert r.status_code == 422
    assert "750" in r.json()["detail"]


def test_custom_backtest_never_reports_baseline_and_export_uses_entered_value(mock_v2_db):
    client, _, _ = mock_v2_db
    payload = {"mode": "amount", "amounts": {"HDFCBANK.NS": 4000, "RELIANCE.NS": 3000, "TCS.NS": 2000, "INFY.NS": 1000}}
    r_bt = client.post("/api/v1/portfolio/backtest", json=payload)
    assert r_bt.status_code == 200, r_bt.text
    bt = r_bt.json()
    assert bt["isBaseline"] is False
    assert bt["portfolioValueInr"] == pytest.approx(10000.0)
    assert len(bt["results"]) == 16

    r_csv = client.post("/api/v1/portfolio/export?format=csv", json=payload)
    assert r_csv.status_code == 200
    assert "INFY" in r_csv.text


def test_v1_dashboard_default_limits_untouched():
    assert config.MIN_ASSETS == 2
    assert config.MAX_ASSETS == 7
    assert config.PORTFOLIO_VALUE_INR == 1_000_000
