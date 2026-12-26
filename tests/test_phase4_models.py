"""Phase 4 tests: Filtered Historical Simulation (FHS) and Acerbi-Szekely Z1/Z2 ES backtest."""

import numpy as np
import pandas as pd
import pytest

from risklens import backtest_report, backtesting as bt, risk_models as rm


def test_causal_ewma_volatilities_by_hand():
    rets = np.array([0.02, -0.01, 0.03, -0.02])
    vols = rm.causal_ewma_volatilities(rets, decay=0.94)
    assert np.isnan(vols[0])
    v1 = 0.02**2
    v2 = 0.94 * v1 + 0.06 * (-0.01) ** 2
    v3 = 0.94 * v2 + 0.06 * 0.03**2
    assert vols[1:] == pytest.approx(np.sqrt([v1, v2, v3]))


def test_fhs_var_es_by_hand():
    window_rets = np.array([-0.04, -0.02, 0.00, 0.02, 0.04])
    window_vols = np.array([0.02, 0.01, 0.01, 0.01, 0.02])
    next_vol = 0.03
    # Standardized shocks: [-2, -2, 0, +2, +2]. Rescaled to 0.03: [-0.06, -0.06, 0, +0.06, +0.06].
    var, es = rm.fhs_var_es(window_rets, window_vols, next_vol, confidence=0.90)
    assert var == pytest.approx(0.06)
    assert es == pytest.approx(0.06)


def test_fhs_handles_zero_volatility_safely():
    flat = np.zeros(10)
    vols = rm.causal_ewma_volatilities(flat, decay=0.94)
    var, es = rm.fhs_var_es(flat, vols, 0.0, confidence=0.99)
    assert var == 0.0 and es == 0.0


def test_fhs_has_no_look_ahead_bias():
    values = np.random.default_rng(14).normal(0.0, 0.012, 80)
    returns = pd.Series(values, index=pd.bdate_range("2024-01-01", periods=80))
    day = returns.index[55]
    shocked = returns.copy()
    shocked.loc[day] = -0.25

    before = rm.estimate_risk(returns, (25,), (0.99, 0.95), 0.94).rolling
    after = rm.estimate_risk(shocked, (25,), (0.99, 0.95), 0.94).rolling
    fhs_before = before.query("model == 'FHS' and date <= @day")
    fhs_after = after.query("model == 'FHS' and date <= @day")
    pd.testing.assert_frame_equal(fhs_before, fhs_after)

    next_day = returns.index[56]
    assert (
        after.query("model == 'FHS' and date == @next_day")["var"].to_numpy()
        > before.query("model == 'FHS' and date == @next_day")["var"].to_numpy()
    ).all()


def test_acerbi_szekely_by_hand():
    # 100 days, p=0.02 (expected 2 exceptions). Two exceptions: L=0.06, ES=0.04 -> ratio 1.5 each.
    losses = np.zeros(100)
    losses[[10, 50]] = 0.06
    vars_ = np.full(100, 0.03)
    es_vals = np.full(100, 0.04)
    stats = bt.acerbi_szekely_stats(losses, vars_, es_vals, probability=0.02)
    assert stats["exceptions"] == 2
    assert stats["mean_loss_over_es"] == pytest.approx(1.5)
    assert stats["max_loss_over_es"] == pytest.approx(1.5)
    assert stats["z1"] == pytest.approx(-0.5)
    assert stats["z2"] == pytest.approx(-0.5)

    # Zero exceptions: Z1 undefined (NaN), Z2 = +1.0 (conservative).
    calm = bt.acerbi_szekely_stats(np.zeros(100), vars_, es_vals, probability=0.02)
    assert calm["exceptions"] == 0 and np.isnan(calm["z1"]) and calm["z2"] == pytest.approx(1.0)


def test_es_backtest_runs_for_all_four_models():
    returns = pd.Series(
        np.random.default_rng(7).normal(0.0, 0.01, 120),
        index=pd.bdate_range("2024-01-01", periods=120),
    )
    rolling = rm.estimate_risk(returns, (25, 45), (0.99, 0.95), 0.94).rolling
    aligned = bt.align_losses(returns, rolling)
    assert "es" in aligned.columns
    table = bt.es_backtest(aligned, draws=300)
    assert len(table) == 2 * 2 * len(rm.MODELS)
    assert set(table["model"]) == set(rm.MODELS)
    assert (table["days"] == 75).all()

    analysis = backtest_report.BacktestAnalysis(
        aligned=aligned, results=pd.DataFrame(), yearly={}, power=pd.DataFrame(),
        window=25, significance=0.05, weights=pd.Series({"A": 1.0}),
    )
    formatted = backtest_report.es_table(analysis)
    assert len(formatted) == len(table)
    assert "Z2" in formatted.columns and "Ref 5%" in formatted.columns
