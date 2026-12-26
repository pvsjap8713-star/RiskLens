"""Unit & API tests for Phase 3-4 decision tools: benchmark, takeaways, A vs B compare, custom stress."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import db
from backend import main as api_main
from risklens import decision_tools


def _synthetic_prices(days: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(123)
    dates = pd.bdate_range("2023-01-02", periods=days)
    bench = rng.normal(0.0005, 0.01, size=days)
    stock_a = bench * 1.2 + rng.normal(0.0, 0.006, size=days)
    stock_b = bench * 0.7 + rng.normal(0.0, 0.005, size=days)
    gold = rng.normal(0.0003, 0.007, size=days)
    return pd.DataFrame(
        {
            "HDFCBANK.NS": 100.0 * np.cumprod(1.0 + stock_a),
            "TCS.NS": 100.0 * np.cumprod(1.0 + stock_b),
            "GOLDBEES.NS": 100.0 * np.cumprod(1.0 + gold),
            "NIFTYBEES.NS": 100.0 * np.cumprod(1.0 + bench),
        },
        index=dates,
    )


def test_benchmark_metrics_identity_and_beta():
    prices = _synthetic_prices(400)
    bench_rets = prices["NIFTYBEES.NS"].pct_change().dropna()
    same = decision_tools.benchmark_metrics(bench_rets, prices["NIFTYBEES.NS"])
    assert same is not None
    assert same["beta"] == pytest.approx(1.0, rel=1e-9)
    assert same["trackingError"] == pytest.approx(0.0, abs=1e-12)
    assert same["correlation"] == pytest.approx(1.0, rel=1e-9)
    assert same["activeReturnAnn"] == pytest.approx(0.0, abs=1e-12)

    a_rets = prices["HDFCBANK.NS"].pct_change().dropna()
    res = decision_tools.benchmark_metrics(a_rets, prices["NIFTYBEES.NS"])
    assert res is not None
    # True beta ~1.2 plus small noise.
    assert 0.9 < res["beta"] < 1.5
    assert res["trackingError"] > 0.05

    # Fewer than 30 matched days -> None cleanly.
    assert decision_tools.benchmark_metrics(bench_rets.head(15), prices["NIFTYBEES.NS"].head(15)) is None


def test_asset_class_breakdown_and_takeaways():
    risk_rows = [
        {"name": "HDFC Bank", "assetClass": "Equity", "weight": 0.50, "amountInr": 5000.0, "shareOfRisk": 0.65},
        {"name": "TCS", "assetClass": "Equity", "weight": 0.30, "amountInr": 3000.0, "shareOfRisk": 0.30},
        {"name": "Gold ETF", "assetClass": "Precious metal", "weight": 0.20, "amountInr": 2000.0, "shareOfRisk": 0.05},
    ]
    cls = decision_tools.asset_class_breakdown(risk_rows)
    assert sum(r["weight"] for r in cls) == pytest.approx(1.0)
    assert sum(r["shareOfRisk"] for r in cls) == pytest.approx(1.0)
    conc = {"hhiWeight": 0.38, "effectiveNWeight": 2.63, "top3Weight": 1.0, "label": "Concentrated"}
    bench = {"ticker": "NIFTYBEES.NS", "beta": 0.85, "trackingError": 0.08, "matchedDays": 400}
    notes = decision_tools.risk_takeaways(risk_rows, conc, bench)
    assert any("HDFC Bank" in n and "more" in n for n in notes)
    assert any("Gold ETF" in n and "diversifier" in n for n in notes)
    assert any("beta = 0.85" in n for n in notes)


def test_custom_stress_shock_class_override_and_guards():
    weights = {"HDFCBANK.NS": 0.5, "TCS.NS": 0.3, "GOLDBEES.NS": 0.2}
    names = {"HDFCBANK.NS": "HDFC Bank", "TCS.NS": "TCS", "GOLDBEES.NS": "Gold ETF"}
    classes = {"HDFCBANK.NS": "Equity", "TCS.NS": "Equity", "GOLDBEES.NS": "Precious metal"}
    res = decision_tools.custom_stress_shock(
        weights,
        names,
        classes,
        10_000.0,
        class_shocks={"Equity": -0.20, "Precious metal": 0.05},
        ticker_shocks={"HDFCBANK.NS": -0.30},
        scenario_name="Bank shock",
    )
    # 0.5*(-0.30) + 0.3*(-0.20) + 0.2*(+0.05) = -0.15 - 0.06 + 0.01 = -0.20
    assert res["portfolioReturn"] == pytest.approx(-0.20, rel=1e-9)
    assert res["portfolioInr"] == pytest.approx(-2000.0, rel=1e-9)

    with pytest.raises(ValueError, match="-100% and \\+100%"):
        decision_tools.custom_stress_shock(weights, names, classes, 10_000.0, class_shocks={"Equity": -1.5})
    with pytest.raises(ValueError, match="positive"):
        decision_tools.custom_stress_shock(weights, names, classes, 0.0, class_shocks={"Equity": -0.1})


def test_compare_portfolios_deltas_and_csv():
    prices = _synthetic_prices(400)
    pa = prices[["HDFCBANK.NS", "TCS.NS"]]
    pb = prices[["HDFCBANK.NS", "TCS.NS", "GOLDBEES.NS"]]
    names = {"HDFCBANK.NS": "HDFC Bank", "TCS.NS": "TCS", "GOLDBEES.NS": "Gold ETF"}
    comp = decision_tools.compare_portfolios(
        pa, {"HDFCBANK.NS": 0.6, "TCS.NS": 0.4},
        pb, {"HDFCBANK.NS": 0.4, "TCS.NS": 0.3, "GOLDBEES.NS": 0.3},
        portfolio_value_inr=10_000.0,
        risk_free_rate=0.065,
        names=names,
        benchmark_prices=prices["NIFTYBEES.NS"],
    )
    assert comp["matchedDays"] == 399
    assert comp["deltaBMinusA"]["annualisedVolatility"] == pytest.approx(
        comp["portfolioB"]["annualisedVolatility"] - comp["portfolioA"]["annualisedVolatility"], rel=1e-9
    )
    assert comp["deltaBMinusA"]["var99Inr"] == pytest.approx(
        comp["portfolioB"]["var99Inr"] - comp["portfolioA"]["var99Inr"], rel=1e-9
    )
    assert comp["insights"]
    csv_text = decision_tools.comparison_to_csv(comp)
    assert "portfolio_a,portfolio_b,delta_b_minus_a" in csv_text

    # Too few common days -> ValueError
    with pytest.raises(ValueError, match="252"):
        decision_tools.compare_portfolios(
            pa.head(100), {"HDFCBANK.NS": 0.5, "TCS.NS": 0.5},
            pb.head(100), {"HDFCBANK.NS": 0.5, "TCS.NS": 0.5, "GOLDBEES.NS": 0.0},
            portfolio_value_inr=10_000.0, risk_free_rate=0.065, names=names,
        )


def test_compare_and_custom_stress_api_endpoints(monkeypatch):
    panel = _synthetic_prices(900)
    version = {
        "version_id": "v_p34",
        "start_date": panel.index[0].date(),
        "end_date": panel.index[-1].date(),
        "end_exclusive": (panel.index[-1] + pd.Timedelta(days=1)).date(),
        "provider": "TestFixture",
        "row_count": len(panel),
        "change_count": 0,
        "sha256": "p34",
        "metadata": {},
    }
    info = {
        "HDFCBANK.NS": {"symbol": "HDFCBANK", "name": "HDFC Bank", "type": "Stock", "asset_class": "Equity"},
        "TCS.NS": {"symbol": "TCS", "name": "TCS", "type": "Stock", "asset_class": "Equity"},
        "GOLDBEES.NS": {"symbol": "GOLDBEES", "name": "Gold ETF", "type": "ETF", "asset_class": "Precious metal"},
    }
    monkeypatch.setattr(db, "get_active_version", lambda: version)
    monkeypatch.setattr(db, "load_core_prices", lambda vid: panel[["HDFCBANK.NS", "TCS.NS", "GOLDBEES.NS"]].copy())
    monkeypatch.setattr(db, "load_cleaning_log", lambda vid: [])
    monkeypatch.setattr(db, "get_symbol_info", lambda tks: {t: info[t] for t in tks if t in info})
    monkeypatch.setattr(
        db,
        "get_cached_custom_assets",
        lambda vid, tks: (
            {
                "NIFTYBEES.NS": {
                    "ticker": "NIFTYBEES.NS",
                    "checked": "Automatic checks",
                    "warnings": [],
                    "log": [],
                    "series": {dt.strftime("%Y-%m-%d"): float(v) for dt, v in panel["NIFTYBEES.NS"].items()},
                }
            }
            if "NIFTYBEES.NS" in tks
            else {}
        ),
    )
    monkeypatch.setattr(db, "load_verified_extreme_moves", lambda: [])

    client = TestClient(api_main.app)
    cmp_body = {
        "portfolioA": {"mode": "amount", "amounts": {"HDFCBANK.NS": 6000, "TCS.NS": 4000}},
        "portfolioB": {"mode": "percent", "weights": {"HDFCBANK.NS": 40, "TCS.NS": 30, "GOLDBEES.NS": 30}},
    }
    r_cmp = client.post("/api/v1/portfolio/compare", json=cmp_body)
    assert r_cmp.status_code == 200, r_cmp.text
    assert r_cmp.json()["portfolioB"]["hhiWeight"] < r_cmp.json()["portfolioA"]["hhiWeight"]

    r_csv = client.post("/api/v1/portfolio/compare/export", json=cmp_body)
    assert r_csv.status_code == 200 and "text/csv" in r_csv.headers["content-type"]

    r_stress = client.post(
        "/api/v1/stress/custom",
        json={
            "portfolio": {"mode": "amount", "amounts": {"HDFCBANK.NS": 5000, "GOLDBEES.NS": 5000}},
            "classShocks": {"Equity": -0.20, "Precious metal": 0.10},
        },
    )
    assert r_stress.status_code == 200, r_stress.text
    assert r_stress.json()["portfolioReturn"] == pytest.approx(-0.05, rel=1e-9)
    assert r_stress.json()["portfolioInr"] == pytest.approx(-500.0, rel=1e-9)

    r_bad = client.post(
        "/api/v1/stress/custom",
        json={
            "portfolio": {"mode": "amount", "amounts": {"HDFCBANK.NS": 5000}},
            "classShocks": {"Equity": -2.0},
        },
    )
    assert r_bad.status_code == 422
