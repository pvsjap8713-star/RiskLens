"""Check the stress tests by hand, and the Stage 4 files."""

import numpy as np
import pandas as pd
import pytest

import run_stage4
from risklens import config, stress
from risklens.analytics import analyse_portfolio
from risklens.backtest_report import outcome
from risklens.stage4 import OUTPUT_FILES, analyse, save_stage4
from risklens.outputs import publish

WEIGHTS = pd.Series({"A": 0.5, "B": 0.5})
DATES = pd.bdate_range("2024-01-01", periods=4)


@pytest.fixture
def two_assets() -> pd.DataFrame:
    # The first and last days lie outside the crisis below.
    return pd.DataFrame({"A": [0.50, -0.10, 0.10, 0.30], "B": [0.50, 0.00, -0.20, 0.30]}, index=DATES)


# --- Past crises ---


def test_crisis_by_hand(two_assets):
    periods = {"Test": (str(DATES[0].date()), str(DATES[2].date()), "example")}
    summary, parts = stress.crisis_analysis(two_assets, WEIGHTS, periods, DATES[0])
    # Day 1: -5%, value 0.95. Day 2: 0.5*10% - 0.5*20% = -5%, value 0.9025.
    row = summary.iloc[0]
    assert row["trading_days"] == 2
    assert row["portfolio_return"] == pytest.approx(-0.0975)
    assert row["deepest_fall"] == pytest.approx(-0.0975)
    # A: -0.05 + 0.95*0.05 = -0.0025. B: 0 - 0.95*0.10 = -0.095.
    assert parts.loc["Test"].tolist() == pytest.approx([-0.0025, -0.095])
    assert parts.loc["Test"].sum() == pytest.approx(row["portfolio_return"])


def test_crisis_matches_rupee_accounts():
    """Follow real money: buy at target weights every close and record each asset's profit."""
    random = np.random.default_rng(2)
    returns = pd.DataFrame(random.normal(-0.01, 0.03, (30, 3)), columns=list("ABC"),
                           index=pd.bdate_range("2024-01-01", periods=30))
    weights = pd.Series({"A": 0.5, "B": 0.3, "C": 0.2})
    money, profit = 1_000_000.0, dict.fromkeys("ABC", 0.0)
    for _, day in returns.iloc[1:].iterrows():
        gains = {asset: money * weights[asset] * day[asset] for asset in "ABC"}
        for asset in "ABC":
            profit[asset] += gains[asset]
        money += sum(gains.values())
    periods = {"Test": ("2024-01-01", str(returns.index[-1].date()), "example")}
    summary, parts = stress.crisis_analysis(returns, weights, periods, returns.index[0])
    assert summary["portfolio_return"].iloc[0] * 1_000_000 == pytest.approx(money - 1_000_000)
    assert (parts.loc["Test"] * 1_000_000).tolist() == pytest.approx(list(profit.values()))


@pytest.mark.parametrize(
    "start, end, message",
    [("2023-12-01", "2024-01-03", "outside"), ("2024-01-02", "2025-01-01", "outside"),
     ("2024-01-03", "2024-01-03", "before the end")],
)
def test_impossible_crisis_dates_are_rejected(two_assets, start, end, message):
    with pytest.raises(ValueError, match=message):
        stress.crisis_analysis(two_assets, WEIGHTS, {"Test": (start, end, "x")}, DATES[0])


def test_worst_day_is_compared_with_the_forecast_for_that_day():
    crises = pd.DataFrame({"worst_day": [DATES[1], DATES[3]], "worst_day_return": [-0.06, -0.01]})
    forecasts = pd.DataFrame({"date": DATES[:3], "model": "Historical", "window": 252, "confidence": 0.99,
                              "var": [0.01, 0.02, 0.03]})
    result = stress.add_var_context(crises, forecasts, 252, 0.99)
    assert result["loss_to_var"].iloc[0] == pytest.approx(3)
    assert np.isnan(result["loss_to_var"].iloc[1])  # no forecast existed for that day


# --- Hypothetical shocks ---


def test_hypothetical_loss_by_hand():
    weights = pd.Series({"A": 0.6, "B": 0.4})
    result = stress.hypothetical_losses({"Shock": {"B": 0.05, "A": -0.20}}, weights)
    assert result.loc["Shock", ["A", "B", "Portfolio"]].tolist() == pytest.approx([-0.12, 0.02, -0.10])


@pytest.mark.parametrize("shock", [{"A": -0.1}, {"A": -0.1, "B": 0, "C": 0}, {"A": -1.5, "B": 0}, {"A": np.nan, "B": 0}])
def test_bad_shocks_are_rejected(shock):
    with pytest.raises(ValueError, match="Shock 'Test'"):
        stress.hypothetical_losses({"Test": shock}, WEIGHTS)


def test_configured_shocks_cover_the_portfolio():
    result = stress.hypothetical_losses(config.HYPOTHETICAL_SHOCKS, pd.Series(config.WEIGHTS))
    # 0.8 * -10% = -8%, worked out by hand for the default weights.
    assert result.loc["Broad equity fall", "Portfolio"] == pytest.approx(-0.08)


# --- Normal and volatile days ---


def test_a_days_own_return_never_decides_its_group():
    values = np.random.default_rng(6).normal(0, 0.01, 60)
    returns = pd.Series(values, index=pd.bdate_range("2024-01-01", periods=60))
    changed = returns.copy()
    changed.iloc[-1] = -0.50
    before, threshold = stress.volatile_days(returns, 5)
    after, new_threshold = stress.volatile_days(changed, 5)
    assert before.index[0] == returns.index[5]
    pd.testing.assert_series_equal(before, after)
    assert threshold == new_threshold  # the last return is never used to judge any day


def test_volatile_spell_is_found():
    calm, wild = [0.001, -0.001] * 20, [0.05, -0.05] * 5
    returns = pd.Series(calm + wild + calm, index=pd.bdate_range("2024-01-01", periods=90))
    volatile, _ = stress.volatile_days(returns, 5)
    assert not volatile.iloc[:35].any()  # the 5 calm days before position 40 cannot reveal the spell
    assert volatile[returns.index[45]] and not volatile.iloc[-1]


def test_regime_figures_by_hand():
    returns = pd.DataFrame({"Portfolio": [0.01, -0.01, -0.03, 0.03], "A": [1, 2, 3, 4], "B": [2, 4, 4, 3]}, index=DATES)
    volatile = pd.Series([False, False, True, True], index=DATES)
    summary, correlations = stress.compare_regimes(returns, volatile)
    table = summary.set_index("regime")
    assert table.loc["Normal", "daily_volatility"] == pytest.approx(0.0141421, abs=1e-6)
    assert table.loc["Volatile", "daily_volatility"] == pytest.approx(0.0424264, abs=1e-6)
    assert table["share_of_days_losing_2_percent"].tolist() == [0, 0.5]
    assert correlations["Normal"].loc["A", "B"] == pytest.approx(1)
    assert correlations["Volatile"].loc["A", "B"] == pytest.approx(-1)


def test_average_correlation_ignores_the_diagonal():
    matrix = pd.DataFrame([[1, 0.2, 0.4], [0.2, 1, 0.6], [0.4, 0.6, 1]])
    assert stress.average_correlation(matrix) == pytest.approx(0.4)


# --- Reports and safe saving ---


def test_words_never_claim_accuracy():
    assert outcome(0.80, 0.05) == "Not rejected"
    assert outcome(0.01, 0.05) == "REJECTED"
    assert outcome(np.nan, 0.05) == "Not calculable"


def test_stage4_files_are_saved_with_matching_numbers(tmp_path, monkeypatch):
    random = np.random.default_rng(12)
    dates = pd.bdate_range("2024-01-01", periods=160)
    prices = pd.DataFrame(100 * np.cumprod(1 + random.standard_t(4, (160, 2)) * 0.01, axis=0), index=dates, columns=["A", "B"])
    settings = {
        "TICKERS": {"A": "Alpha & Co", "B": "Beta"}, "VAR_WINDOWS": (30, 50), "VOLATILITY_DAYS": 10,
        "CRISIS_PERIODS": {"Test crisis": (str(dates[90].date()), str(dates[110].date()), "example")},
        "HYPOTHETICAL_SHOCKS": {"Test shock": {"A": -0.2, "B": 0.1}},
    }
    for name, value in settings.items():
        monkeypatch.setattr(config, name, value)
    backtests, stresses = analyse(prices, analyse_portfolio(prices, {"A": 0.5, "B": 0.5}, 252))
    publish(tmp_path / "stage4", OUTPUT_FILES, lambda folder: save_stage4(backtests, stresses, folder))

    folder = tmp_path / "stage4"
    assert sorted(f.name for f in folder.iterdir()) == sorted(OUTPUT_FILES)
    saved = pd.read_csv(folder / "backtest_results.csv")
    assert saved["exceptions"].tolist() == backtests.results["exceptions"].tolist()
    page = (folder / "backtest_report.html").read_text(encoding="utf-8")
    assert "does not mean accurate" in page and page.count('class="plotly-graph-div"') == 5
    # The exceptions counted in the charts must be those of the table.
    for row in backtests.results.itertuples():
        assert f"{row.model}: {row.exceptions} exceptions" in page
    stress_page = (folder / "stress_report.html").read_text(encoding="utf-8")
    assert "Alpha &amp; Co" in stress_page and "-5.0%" in stress_page and "INR -50,000" in stress_page
    assert "not forecasts and have no probability" in stress_page


def test_failed_stage4_run_keeps_old_results(tmp_path, monkeypatch):
    folder = tmp_path / "stage4"
    publish(folder, ["old.txt"], lambda f: (f / "old.txt").write_text("old", encoding="utf-8"))
    monkeypatch.setattr(config, "STAGE4_FOLDER", folder)
    monkeypatch.setattr(config, "CLEAN_FILE", tmp_path / "missing.csv")
    with pytest.raises(SystemExit, match="STOPPED"):
        run_stage4.main()
    assert (folder / "old.txt").read_text(encoding="utf-8") == "old"


def test_contribution_chart_places_positive_only_label_on_right():
    from risklens.stage4_charts import contribution_chart

    contributions = pd.DataFrame({"A": [0.05, -0.05], "B": [0.03, 0.02]}, index=["All positive", "Mixed"])
    totals = contributions.sum(axis=1)
    figure = contribution_chart(contributions, totals)
    annotations = {a.y: a for a in figure.layout.annotations}
    assert annotations["All positive"].x == pytest.approx(0.08)
    assert annotations["All positive"].xanchor == "left"
    assert annotations["Mixed"].x == pytest.approx(-0.05)
    assert annotations["Mixed"].xanchor == "right"
