"""Phase 3 tests: Sharpe/Sortino/Calmar, buy-and-hold vs rebalancing, exact binomial & Basel zones."""

import numpy as np
import pandas as pd
import pytest
from scipy.stats import binomtest

from risklens import analytics as an
from risklens import backtest_report, backtesting as bt


def test_risk_adjusted_metrics_by_hand():
    dates = pd.bdate_range("2024-01-01", periods=5)
    returns = pd.Series([0.02, -0.01, 0.03, -0.02, 0.01], index=dates)
    wealth = an.wealth_index(returns, dates[0] - pd.Timedelta(days=1))
    metrics = an.risk_adjusted_metrics(returns, wealth, days_per_year=252, risk_free_rate=0.0)

    expected_sharpe = (returns.mean() / returns.std(ddof=1)) * np.sqrt(252)
    downside = np.minimum(returns.to_numpy(), 0.0)
    expected_sortino = (returns.mean() / np.sqrt(np.mean(downside**2))) * np.sqrt(252)
    expected_calmar = an.annualised_return(returns, 252) / abs(an.max_drawdown(wealth).size)
    assert metrics["sharpe"] == pytest.approx(expected_sharpe)
    assert metrics["sortino"] == pytest.approx(expected_sortino)
    assert metrics["calmar"] == pytest.approx(expected_calmar)

    # Higher risk-free rate reduces Sharpe and Sortino.
    higher_rf = an.risk_adjusted_metrics(returns, wealth, days_per_year=252, risk_free_rate=0.10)
    assert higher_rf["sharpe"] < metrics["sharpe"]
    assert higher_rf["sortino"] < metrics["sortino"]


def test_risk_adjusted_metrics_rejects_invalid_rf():
    dates = pd.bdate_range("2024-01-01", periods=3)
    returns = pd.Series([0.01, 0.02, 0.01], index=dates)
    wealth = an.wealth_index(returns, dates[0] - pd.Timedelta(days=1))
    with pytest.raises(ValueError, match="greater than -100%"):
        an.risk_adjusted_metrics(returns, wealth, 252, risk_free_rate=-1.0)


def test_buy_and_hold_vs_rebalancing_and_cost_drag():
    dates = pd.date_range("2024-01-01", periods=3)
    prices = pd.DataFrame({"A": [100.0, 200.0, 100.0], "B": [100.0, 100.0, 100.0]}, index=dates)
    weights = {"A": 0.5, "B": 0.5}

    wealth_0, summary_0 = an.buy_and_hold_comparison(prices, weights, days_per_year=252, cost_bps=0.0)
    # Buy and hold returns to 100; daily rebalanced sells high/buys low -> 1.50 * 0.75 * 100 = 112.5.
    assert wealth_0["Buy and hold"].tolist() == pytest.approx([100.0, 150.0, 100.0])
    assert wealth_0["Daily rebalanced"].tolist() == pytest.approx([100.0, 150.0, 112.5])
    assert summary_0.loc[1, "Annual turnover (one-way)"] == 0.0
    assert summary_0.loc[0, "Annual turnover (one-way)"] == pytest.approx(252 / 6)

    wealth_cost, summary_cost = an.buy_and_hold_comparison(prices, weights, days_per_year=252, cost_bps=25.0)
    assert wealth_cost.iloc[-1, 0] < wealth_0.iloc[-1, 0]
    assert summary_cost.loc[1, "Total return"] == pytest.approx(summary_0.loc[1, "Total return"])


def test_exact_binomial_fixes_zero_exception_quirk():
    # At n=250, p=0.01, observing 0 exceptions has one-sided P(X=0)=8.1% and two-sided exact p=18.9%:
    # NOT rejected by exact test, whereas chi-square LR approximation gives p < 0.05.
    from scipy.stats import binom

    p_exact = bt.exact_binomial_p_value(0, 250, 0.01)
    assert binom.pmf(0, 250, 0.01) == pytest.approx(0.99**250, abs=1e-6)
    assert p_exact == pytest.approx(binomtest(0, 250, 0.01).pvalue)
    assert p_exact > 0.05
    result = bt.run_tests(np.zeros(250, dtype=bool), 0.01, draws=10)
    assert result["kupiec_p"] < 0.05  # chi-square quirk
    assert result["binomial_p"] > 0.05


@pytest.mark.parametrize("exceptions, zone, multiplier", [
    (0, "Green", 3.00), (4, "Green", 3.00), (5, "Yellow", 3.40),
    (6, "Yellow", 3.50), (9, "Yellow", 3.85), (10, "Red", 4.00),
])
def test_basel_zones_and_multipliers(exceptions, zone, multiplier):
    assert bt.basel_zone(exceptions) == (zone, multiplier)


def test_basel_traffic_light_uses_latest_250_days():
    dates = pd.bdate_range("2025-01-01", periods=300)
    # Put 6 exceptions in the first 50 days (outside Basel window) and 4 in the last 250.
    hits = np.zeros(300, dtype=bool)
    hits[:6] = True
    hits[-4:] = True
    aligned = pd.DataFrame({
        "date": dates, "model": "Historical", "window": 252, "confidence": 0.99, "exception": hits,
    })
    traffic = bt.basel_traffic_light(aligned, window=252, confidence=0.99, days=250)
    assert traffic["days"].tolist() == [250]
    assert traffic["exceptions"].tolist() == [4]
    assert traffic["zone"].tolist() == ["Green"]
    assert traffic["multiplier"].tolist() == [3.00]

    analysis = backtest_report.BacktestAnalysis(
        aligned=aligned, results=pd.DataFrame(), yearly={}, power=pd.DataFrame(),
        window=252, significance=0.05, weights=pd.Series({"A": 1.0}),
    )
    table = backtest_report.basel_table(analysis)
    assert table["Basel zone"].tolist() == ["Green"]
    assert table["Capital multiplier"].tolist() == ["3.00x"]
