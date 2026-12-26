"""Check the backtests against hand calculations, published values and exact counting."""

from itertools import combinations
from math import comb, log

import numpy as np
import pandas as pd
import pytest

from risklens import backtesting as bt
from risklens.risk_models import estimate_risk


def hits(text: str) -> np.ndarray:
    return np.array([c == "1" for c in text])


# --- Alignment ---


@pytest.fixture
def returns() -> pd.Series:
    values = np.random.default_rng(4).normal(0, 0.01, 80)
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=80))


def rolling_of(returns: pd.Series) -> pd.DataFrame:
    return estimate_risk(returns, (20, 40), (0.99, 0.95), 0.94).rolling


def test_exceptions_by_hand():
    dates = pd.bdate_range("2024-01-01", periods=5)
    returns = pd.Series([0.00, -0.03, -0.02, 0.05, -0.01], index=dates)
    forecasts = pd.DataFrame(
        {"date": dates[1:], "model": "Historical", "window": 1, "confidence": 0.99, "var": [0.02, 0.02, 0.02, 0.02]}
    )
    aligned = bt.align_losses(returns, forecasts)
    assert aligned["loss"].tolist() == pytest.approx([0.03, 0.02, -0.05, 0.01])
    # A loss of 3% is beyond 2%. A loss equal to VaR is not. A large GAIN is never an exception.
    assert aligned["exception"].tolist() == [True, False, False, False]


def test_each_forecast_meets_the_loss_of_its_own_day(returns):
    aligned = bt.align_losses(returns, rolling_of(returns))
    assert (aligned["loss"].to_numpy() == -returns[aligned["date"]].to_numpy()).all()
    assert (aligned["last_data_used"] < aligned["date"]).all()
    positions = returns.index.get_indexer(aligned["date"]) - returns.index.get_indexer(aligned["last_data_used"])
    assert (positions == 1).all()  # exactly the previous trading day


def test_a_crash_changes_its_own_loss_but_not_its_own_forecast(returns):
    day = returns.index[60]
    crashed = returns.copy()
    crashed[day] = -0.40
    before = bt.align_losses(returns, rolling_of(returns)).query("date == @day")
    after = bt.align_losses(crashed, rolling_of(crashed)).query("date == @day")
    assert (after["var"] == before["var"]).all()
    assert (after["loss"] == 0.40).all() and after["exception"].all()


def test_forecast_without_an_outcome_is_rejected(returns):
    rolling = rolling_of(returns)
    with pytest.raises(ValueError, match="no matching"):
        bt.align_losses(returns.iloc[:-1], rolling)


def test_models_are_compared_on_the_same_dates(returns):
    results = bt.backtest(bt.align_losses(returns, rolling_of(returns)))
    assert len(results) == 2 * 2 * len(bt.MODELS)
    assert (results["days"] == 40).all() and results["first_date"].nunique() == 1


# --- Kupiec test ---


@pytest.mark.parametrize(
    "exceptions, days, statistic",
    [(20, 2256, 0.31), (26, 2256, 0.51), (13, 213, 25.86), (16, 213, 37.72), (33, 2469, 2.56), (42, 2469, 10.13)],
)
def test_kupiec_matches_the_research_paper(exceptions, days, statistic):
    """These values were calculated in Excel for the paper, at 99% confidence."""
    assert bt.kupiec_statistic(exceptions, days, 0.01) == pytest.approx(statistic, abs=0.005)


def test_kupiec_written_out():
    # 5 exceptions in 100 days against a promised 1%.
    expected = -2 * (95 * log(0.99) + 5 * log(0.01)) + 2 * (95 * log(0.95) + 5 * log(0.05))
    assert bt.kupiec_statistic(5, 100, 0.01) == pytest.approx(expected)
    result = bt.run_tests(hits("1" * 5 + "0" * 95), 0.01, draws=10)
    assert result["kupiec_lr"] == pytest.approx(expected)


def test_kupiec_is_zero_when_the_rate_is_exactly_right():
    assert bt.kupiec_statistic(5, 100, 0.05) == pytest.approx(0, abs=1e-12)


def test_kupiec_without_any_exception():
    # The formula reduces to -2 * days * ln(0.99).
    assert bt.kupiec_statistic(0, 250, 0.01) == pytest.approx(-2 * 250 * log(0.99))


def test_kupiec_ranges_match_the_published_table():
    """Non-rejection ranges for 510 and 1,000 days in Kupiec (1995)."""
    table = bt.kupiec_power([510, 1000], (0.99, 0.95), 0.05).set_index(["confidence", "days"])
    ranges = {k: (r["fewest_not_rejected"], r["most_not_rejected"]) for k, r in table.iterrows()}
    assert ranges == {(0.99, 510): (2, 10), (0.99, 1000): (5, 16), (0.95, 510): (17, 35), (0.95, 1000): (38, 64)}


def test_power_by_adding_binomial_probabilities():
    row = bt.kupiec_power([250], (0.99,), 0.05).iloc[0]
    low, high = int(row["fewest_not_rejected"]), int(row["most_not_rejected"])
    missed = sum(comb(250, k) * 0.02**k * 0.98 ** (250 - k) for k in range(low, high + 1))
    assert row["chance_of_catching"] == pytest.approx(1 - missed)


# --- Christoffersen tests ---


def test_transitions_by_hand():
    # Steps: 00 00 00 01 11 11 10 00 00
    assert [int(n) for n in bt.transition_counts(hits("0000111000"))] == [5, 1, 1, 2]


def test_independence_written_out():
    # After a quiet day 1 of 6; after an exception 2 of 3; overall 3 of 9.
    separate = 5 * log(5 / 6) + log(1 / 6) + log(1 / 3) + 2 * log(2 / 3)
    together = 6 * log(2 / 3) + 3 * log(1 / 3)
    result = bt.run_tests(hits("0000111000"), 0.05, draws=10)
    assert result["independence_lr"] == pytest.approx(2 * (separate - together))
    assert result["independence_lr"] == pytest.approx(2.2314, abs=1e-4)
    assert result["rate_after_quiet_day"] == pytest.approx(1 / 6)
    assert result["rate_after_exception"] == pytest.approx(2 / 3)


def test_independence_is_zero_when_yesterday_does_not_matter():
    # Steps: 00 01 11 10 00 00 01 10 00: one third after a quiet day AND after an exception.
    assert bt.run_tests(hits("0011000100"), 0.05, draws=10)["independence_lr"] == pytest.approx(0, abs=1e-12)


def test_conditional_coverage_is_the_sum_with_two_degrees_of_freedom():
    result = bt.run_tests(hits("0000111000"), 0.05, draws=10)
    assert result["conditional_lr"] == pytest.approx(result["kupiec_lr"] + result["independence_lr"])
    # For two degrees of freedom the chi-square p-value is simply exp(-LR / 2).
    assert result["conditional_p"] == pytest.approx(np.exp(-result["conditional_lr"] / 2))


def test_simulated_p_value_against_every_possible_order():
    """10 days with 3 exceptions can be ordered in 120 ways. Count them all."""
    observed = hits("0000111000")
    statistic = bt.independence_statistic(*bt.transition_counts(observed))
    orders = np.zeros((120, 10), dtype=bool)
    for row, places in enumerate(combinations(range(10), 3)):
        orders[row, list(places)] = True
    exact = (bt.independence_statistic(*bt.transition_counts(orders)) >= statistic - 1e-9).mean()
    simulated = bt.run_tests(observed, 0.05, draws=20_000)["independence_p_simulated"]
    assert simulated == pytest.approx(exact, abs=0.015)


def test_clustered_exceptions_are_detected_and_spread_ones_are_not():
    clustered = bt.run_tests(hits("0" * 200 + "1" * 10 + "0" * 190), 0.025, draws=500)
    spread = bt.run_tests(hits(("0" * 39 + "1") * 10), 0.025, draws=500)
    assert clustered["exceptions"] == spread["exceptions"] == 10
    assert clustered["kupiec_p"] == pytest.approx(1) and spread["kupiec_p"] == pytest.approx(1)
    assert clustered["independence_p_simulated"] < 0.01 and spread["independence_p_simulated"] > 0.05


@pytest.mark.parametrize("sequence", ["0" * 50, "0" * 49 + "1"])
def test_clustering_is_not_calculable_without_evidence(sequence):
    result = bt.run_tests(hits(sequence), 0.01, draws=10)
    assert np.isnan(result["independence_p"]) and np.isnan(result["conditional_p_simulated"])
    assert not np.isnan(result["kupiec_p"])


def test_a_correct_model_is_rejected_about_as_often_as_promised():
    """2,000 imaginary models that are exactly right: about 5% must be rejected by bad luck."""
    random = np.random.default_rng(8)
    counts = (random.random((2000, 1000)) < 0.05).sum(axis=1)
    rejected = (bt.kupiec_statistic(counts, 1000, 0.05) > 3.841).mean()
    assert 0.03 < rejected < 0.07


def test_exceptions_by_year_add_up(returns):
    aligned = bt.align_losses(returns, rolling_of(returns))
    yearly = bt.exceptions_by_year(aligned, 20, 0.95)
    part = aligned.query("window == 20 and confidence == 0.95")
    assert yearly["days"].sum() == 60 and yearly["expected"].sum() == pytest.approx(3)
    for model in bt.MODELS:
        assert yearly[model].sum() == part.query("model == @model")["exception"].sum()


def test_findings_ignores_tiny_partial_year():
    from risklens.backtest_report import BacktestAnalysis, findings

    yearly = pd.DataFrame({
        "year": [2024, 2025], "days": [250, 3], "expected": [2.5, 0.03],
        "Historical": [5, 1], "Normal": [4, 0], "EWMA": [4, 0], "FHS": [4, 0],
    })
    results = pd.DataFrame([{
        "confidence": 0.99, "window": 252, "model": "Historical", "days": 253,
        "expected": 2.53, "exceptions": 6, "rate": 6 / 253, "kupiec_lr": 3.2,
        "kupiec_p": 0.07, "independence_p_simulated": 1.0,
    }])
    analysis = BacktestAnalysis(
        aligned=pd.DataFrame(), results=results, yearly={0.99: yearly},
        power=pd.DataFrame(), window=252, significance=0.05, weights=pd.Series({"A": 1.0}),
    )
    notes = findings(analysis)
    assert any("worst year was 2024" in note for note in notes)
