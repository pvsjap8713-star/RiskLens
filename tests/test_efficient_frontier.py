"""Independent verification tests for risklens.frontier (Markowitz Mean-Variance)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from risklens import frontier
from tests.test_v2_amount_unlimited import mock_v2_db  # noqa: F401


def _synthetic_prices(n_days: int = 800, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2021-01-01", periods=n_days)
    # 4 correlated assets with distinct risk/return profiles
    means = np.array([0.0007, 0.0005, 0.0009, 0.00035])
    vols = np.array([0.012, 0.010, 0.018, 0.007])
    corr = np.array([
        [1.0, 0.45, 0.35, 0.05],
        [0.45, 1.0, 0.30, 0.00],
        [0.35, 0.30, 1.0, -0.05],
        [0.05, 0.00, -0.05, 1.0],
    ])
    cov = np.outer(vols, vols) * corr
    rets = rng.multivariate_normal(means, cov, size=n_days - 1)
    prices = 100.0 * np.vstack([np.ones((1, 4)), np.cumprod(1.0 + rets, axis=0)])
    return pd.DataFrame(prices, index=dates, columns=["A.NS", "B.NS", "C.NS", "D.NS"])


def test_two_asset_gmv_matches_closed_form_formula():
    prices = _synthetic_prices()[["A.NS", "C.NS"]]
    rets = prices.pct_change().dropna()
    cov = rets.cov(ddof=1).to_numpy() * 252
    s1_sq, s2_sq, s12 = cov[0, 0], cov[1, 1], cov[0, 1]
    expected_w1 = (s2_sq - s12) / (s1_sq + s2_sq - 2 * s12)
    expected_w1 = float(np.clip(expected_w1, 0.0, 1.0))

    res = frontier.compute_efficient_frontier(
        prices,
        {"A.NS": 0.5, "C.NS": 0.5},
        risk_free_rate=0.06,
        max_weight=1.0,
    )
    assert res["minVariance"]["weights"]["A.NS"] == pytest.approx(expected_w1, abs=1e-4)
    assert sum(res["minVariance"]["weights"].values()) == pytest.approx(1.0, abs=1e-5)


def test_frontier_optimality_and_max_weight_cap():
    prices = _synthetic_prices()
    weights = {"A.NS": 0.25, "B.NS": 0.25, "C.NS": 0.25, "D.NS": 0.25}
    res = frontier.compute_efficient_frontier(
        prices, weights, risk_free_rate=0.05, max_weight=1.0, n_frontier=25, n_random=200
    )

    gmv_vol = res["minVariance"]["volatility"]
    # GMV must have volatility <= every asset and <= every random & frontier portfolio
    assert all(gmv_vol <= a["volatility"] + 1e-7 for a in res["assets"])
    assert all(gmv_vol <= p["volatility"] + 1e-6 for p in res["randomCloud"])
    assert all(gmv_vol <= p["volatility"] + 1e-6 for p in res["frontier"])

    # Tangency / Max Sharpe must dominate active portfolio and random cloud
    tan = res["maxSharpe"]
    assert tan is not None
    assert tan["sharpe"] >= res["active"]["sharpe"] - 1e-6
    assert all(tan["sharpe"] >= p["sharpe"] - 1e-4 for p in res["randomCloud"])
    assert len(res["capitalAllocationLine"]) == 2

    # Determinism check
    res2 = frontier.compute_efficient_frontier(
        prices, weights, risk_free_rate=0.05, max_weight=1.0, n_frontier=25, n_random=200
    )
    assert res["randomCloud"] == res2["randomCloud"]

    # Max weight cap respected everywhere
    capped = frontier.compute_efficient_frontier(
        prices, weights, risk_free_rate=0.05, max_weight=0.40, n_frontier=20, n_random=150
    )
    assert all(w <= 0.40 + 1e-5 for w in capped["minVariance"]["weights"].values())
    if capped["maxSharpe"] is not None:
        assert all(w <= 0.40 + 1e-5 for w in capped["maxSharpe"]["weights"].values())
    for pt in capped["frontier"]:
        assert all(w <= 0.40 + 1e-5 for w in pt["weights"].values())


def test_frontier_guards_infeasible_cap_single_asset_and_low_returns():
    prices = _synthetic_prices()
    # Single asset rejected
    with pytest.raises(ValueError, match="at least 2"):
        frontier.compute_efficient_frontier(prices[["A.NS"]], {"A.NS": 1.0})

    # Infeasible max weight (0.20 * 4 = 0.80 < 1.0)
    with pytest.raises(ValueError, match="infeasible"):
        frontier.compute_efficient_frontier(
            prices, {"A.NS": 0.25, "B.NS": 0.25, "C.NS": 0.25, "D.NS": 0.25}, max_weight=0.20
        )

    # Risk-free rate far above all historical asset returns -> no positive-slope tangency portfolio
    high_rf = frontier.compute_efficient_frontier(
        prices, {"A.NS": 0.25, "B.NS": 0.25, "C.NS": 0.25, "D.NS": 0.25}, risk_free_rate=0.95
    )
    assert high_rf["maxSharpe"] is None
    assert high_rf["maxSharpeNote"] is not None
    assert high_rf["capitalAllocationLine"] == []


def test_frontier_api_endpoint(mock_v2_db):  # noqa: F811
    client, _, _ = mock_v2_db

    # Valid 4-stock amount-mode request
    r = client.post(
        "/api/v1/portfolio/frontier",
        json={
            "portfolio": {
                "mode": "amount",
                "amounts": {"HDFCBANK.NS": 4000, "RELIANCE.NS": 3000, "TCS.NS": 2000, "INFY.NS": 1000},
                "riskFreeRate": 0.065,
            },
            "maxWeight": 0.6,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["holdingCount"] == 4
    assert body["maxWeight"] == pytest.approx(0.6)
    assert len(body["frontier"]) >= 2
    assert len(body["assets"]) == 4
    assert sum(body["minVariance"]["weights"].values()) == pytest.approx(1.0, abs=1e-4)

    # 1-stock rejected cleanly with 422
    r1 = client.post(
        "/api/v1/portfolio/frontier",
        json={"portfolio": {"mode": "amount", "amounts": {"HDFCBANK.NS": 4000}}, "maxWeight": 1.0},
    )
    assert r1.status_code == 422
