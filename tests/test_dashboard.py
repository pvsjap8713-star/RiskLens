"""Check the dashboard's calculations and its rules for the saved baseline."""

import io
import json

import numpy as np
import pandas as pd
import pytest
from market import Market, install

from risklens import config, dashboard
from risklens.analytics import analyse_portfolio
from risklens.custom_data import prepare_prices
from risklens.dashboard import (
    allocation_problem, backtest_portfolio, calculate, equal_percentages, load_baseline, ticker_to_add, to_weights,
)
from risklens.dashboard_report import build_csv, build_report, limitations
from risklens.outputs import publish
from risklens.risk_models import estimate_risk
from risklens.stage4 import OUTPUT_FILES, analyse, save_stage4

NAMES = {"A": "Alpha", "B": "Beta", "C": "Gamma"}


@pytest.fixture
def verified(monkeypatch, tmp_path) -> pd.DataFrame:
    return install(Market(), monkeypatch, tmp_path)


# --- Allocations ---


@pytest.mark.parametrize(
    "entered, words",
    [
        ({"A": 50, "B": 45}, "Add 5.00"), ({"A": 80, "B": 40}, "Remove 20.00"), ({"A": 110, "B": -10}, "Alpha must be"),
        ({"A": 100, "B": None}, "Enter a percentage for Beta"), ({"A": 100, "B": float("nan")}, "for Beta"),
        ({"A": 100}, "at least 2"), ({}, "at least 2"), (dict.fromkeys("ABCDEFGH", 12.5), "at most 7"),
    ],
)
def test_invalid_allocations_are_explained(entered, words):
    assert words in allocation_problem(entered, NAMES)


@pytest.mark.parametrize("entered", [{"A": 60, "B": 40}, {"A": 100, "B": 0}, {"A": 33.33, "B": 33.33, "C": 33.34}])
def test_valid_allocations_become_weights(entered):
    assert allocation_problem(entered, NAMES) is None
    weights = to_weights(entered)
    assert sum(weights.values()) == pytest.approx(1, abs=1e-12)
    assert weights["A"] == pytest.approx(entered["A"] / 100)


@pytest.mark.parametrize("count", range(2, 8))
def test_equal_percentages_add_up_exactly(count):
    shares = equal_percentages(list("ABCDEFG")[:count])
    assert allocation_problem(shares, NAMES) is None
    assert round(sum(shares.values()), 2) == 100


def test_adding_a_ticker():
    assert ticker_to_add(" infy ", ["TCS.NS"]) == "INFY.NS"
    with pytest.raises(ValueError, match="already"):
        ticker_to_add("TCS", ["TCS.NS"])
    with pytest.raises(ValueError, match="not in the list"):
        ticker_to_add("NOTREAL", [])
    with pytest.raises(ValueError, match="at most 7"):
        ticker_to_add("INFY", [f"X{i}.NS" for i in range(7)])


# --- Calculations ---


@pytest.mark.parametrize("tickers", [
    ["INFY.NS", "ITC.NS"], ["INFY.NS", "TCS.NS", "GOLDBEES.NS"],
    ["INFY.NS", "ITC.NS", "NIFTYBEES.NS", "WIPRO.NS", "LT.NS", "SBIN.NS", "TCS.NS"],
])
def test_results_are_consistent_for_every_portfolio_size(verified, tickers):
    raw = np.arange(1, len(tickers) + 1)
    weights = dict(zip(tickers, raw / raw.sum()))
    prices = prepare_prices(tickers, verified).prices
    results = calculate(prices, weights)

    # Portfolio returns and volatility, recalculated here with plain NumPy.
    values = prices.to_numpy()
    expected = (values[1:] / values[:-1] - 1) @ np.array(list(weights.values()))
    portfolio = results.portfolio
    assert portfolio.returns["Portfolio"].to_numpy() == pytest.approx(expected)
    volatility = expected.std(ddof=1) * 252**0.5
    assert portfolio.performance.loc["Portfolio", "annualised_volatility"] == pytest.approx(volatility)
    assert portfolio.risk["risk_contribution"].sum() == pytest.approx(volatility)
    assert portfolio.correlation.shape == (len(tickers), len(tickers))
    growth = np.concatenate([[1], np.cumprod(1 + expected)])
    fall = (growth / np.maximum.accumulate(growth) - 1).min()
    assert portfolio.performance.loc["Portfolio", "max_drawdown"] == pytest.approx(fall)

    row = results.next_day("Historical", 252, 0.99)
    assert row["var"] == pytest.approx(-np.quantile(expected[-252:], 0.01))
    assert row["var_inr"] == pytest.approx(row["var"] * config.PORTFOLIO_VALUE_INR)
    assert row["es"] == pytest.approx(-np.sort(expected[-252:])[:3].mean())

    for crisis in results.crises.itertuples():
        assert results.crisis_contributions.loc[crisis.crisis].sum() == pytest.approx(crisis.portfolio_return)
    for name, shock in results.shocks.items():
        assert results.scenarios.loc[name, "Portfolio"] == pytest.approx(sum(weights[t] * shock[t] for t in tickers))


def test_original_portfolio_gives_the_same_numbers_as_stages_2_and_3(verified):
    results = calculate(prepare_prices(list(config.WEIGHTS), verified).prices, config.WEIGHTS)
    stage2 = analyse_portfolio(verified, config.WEIGHTS, 252)
    pd.testing.assert_frame_equal(results.portfolio.performance, stage2.performance)
    stage3 = estimate_risk(stage2.returns["Portfolio"], (252, 500), (0.99, 0.95), 0.94)
    assert results.risk.latest["var"].tolist() == pytest.approx(stage3.latest["var"].tolist())


def test_future_prices_do_not_change_past_estimates(verified):
    prices = prepare_prices(["INFY.NS", "ITC.NS"], verified).prices
    changed = prices.copy()
    changed.iloc[-1] *= 0.5
    weights = {"INFY.NS": 0.5, "ITC.NS": 0.5}
    before, after = (calculate(p, weights).risk.rolling for p in (prices, changed))
    pd.testing.assert_series_equal(before["var"], after["var"])


def test_uncovered_crises_are_left_out(monkeypatch):
    monkeypatch.setattr(config, "CRISIS_PERIODS", {"Old": ("2018-01-01", "2018-02-01", "x"), "New": ("2024-01-01", "2024-02-01", "x")})
    assert list(dashboard.covered_crises(pd.Timestamp("2022-05-17"))) == ["New"]


# --- Backtests: own and baseline ---


@pytest.fixture
def baseline(verified) -> pd.DataFrame:
    backtests, stresses = analyse(verified, analyse_portfolio(verified, config.WEIGHTS, 252))
    publish(config.STAGE4_FOLDER, OUTPUT_FILES, lambda folder: save_stage4(backtests, stresses, folder))
    return backtests.results


def test_own_backtest_belongs_to_the_applied_portfolio(verified, baseline):
    prices = prepare_prices(["INFY.NS", "ITC.NS"], verified).prices
    own = backtest_portfolio(calculate(prices, {"INFY.NS": 0.7, "ITC.NS": 0.3}))
    assert own.weights.to_dict() == {"INFY.NS": 0.7, "ITC.NS": 0.3}
    losses = -(prices.pct_change() @ pd.Series({"INFY.NS": 0.7, "ITC.NS": 0.3}))
    assert own.aligned["loss"].tolist() == pytest.approx(losses[own.aligned["date"]].tolist())
    assert (own.aligned["last_data_used"] < own.aligned["date"]).all()
    assert (own.results["days"] == len(prices) - 1 - 500).all()

    same = backtest_portfolio(calculate(verified, config.WEIGHTS))
    pd.testing.assert_frame_equal(same.results, baseline)  # the same method as Stage 4


def test_baseline_loads_with_its_own_weights(baseline):
    saved = load_baseline(config.STAGE4_FOLDER)
    assert saved.weights.to_dict() == config.WEIGHTS
    assert saved.results["exceptions"].tolist() == baseline["exceptions"].tolist()


def test_outdated_or_changed_baseline_is_refused(baseline, monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="run_stage4"):
        load_baseline(tmp_path / "nothing")
    with monkeypatch.context() as change:
        change.setattr(config, "WEIGHTS", {**config.WEIGHTS, "TCS.NS": 0.1, "GOLDBEES.NS": 0.3})
        with pytest.raises(ValueError, match="outdated.*weights"):
            load_baseline(config.STAGE4_FOLDER)
    file = config.STAGE4_FOLDER / "backtest_results.csv"
    file.write_text(file.read_text(encoding="utf-8").replace("Historical", "Historic"), encoding="utf-8")
    with pytest.raises(ValueError, match="was changed"):
        load_baseline(config.STAGE4_FOLDER)


def test_record_lists_every_saved_file(baseline):
    record = json.loads((config.STAGE4_FOLDER / "record.json").read_text(encoding="utf-8"))
    assert set(record["files"]) | {"record.json"} == set(OUTPUT_FILES)


# --- Downloads ---


def test_downloads_describe_the_applied_portfolio(verified):
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    results = calculate(data.prices, {"INFY.NS": 0.7, "ITC.NS": 0.3})
    page = build_report(results, data)
    assert "INFY 70%, ITC 30%" in page and "Automatic checks" in page
    assert "says nothing about this one" in page and "Kupiec" not in page
    assert f"{results.latest_var:.2%}" in page

    figures = pd.read_csv(io.StringIO(build_csv(results)))
    var = figures.query("item == 'Historical 99% 252 days' and measure == 'VaR'")["value"].iloc[0]
    assert var == pytest.approx(results.latest_var)


def test_limitations_mention_reliance_only_when_it_is_held(verified):
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert not any("Reliance" in t for t in limitations(calculate(data.prices, {"INFY.NS": 0.5, "ITC.NS": 0.5})))
    assert any("Reliance" in t for t in limitations(calculate(verified, config.WEIGHTS)))
