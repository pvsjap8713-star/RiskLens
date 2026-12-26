"""Check every formula against an answer worked out separately by hand."""

import statistics

import numpy as np
import pandas as pd
import pytest

from risklens import analytics as an
from risklens import config

DATES = pd.date_range("2024-01-01", periods=4)


def series(values: list[float]) -> pd.Series:
    return pd.Series(values, index=pd.date_range("2024-01-01", periods=len(values)), dtype=float)


@pytest.fixture
def prices() -> pd.DataFrame:
    return pd.DataFrame({"A": [100, 110, 99, 108.9], "B": [50, 50, 55, 44]}, index=DATES, dtype=float)


# --- Returns and weights ---


def test_daily_returns_by_hand(prices):
    returns = an.daily_returns(prices)
    assert returns["A"].tolist() == pytest.approx([0.10, -0.10, 0.10])
    assert returns["B"].tolist() == pytest.approx([0.00, 0.10, -0.20])


def test_missing_price_is_rejected(prices):
    prices.iloc[2, 0] = np.nan
    with pytest.raises(ValueError, match="missing"):
        an.daily_returns(prices)


def test_portfolio_returns_by_hand(prices):
    # 60% A, 40% B. Day 1: 0.6*10% + 0 = 6%. Day 2: -6% + 4% = -2%. Day 3: 6% - 8% = -2%.
    weights = an.check_weights({"A": 0.6, "B": 0.4}, ["A", "B"])
    result = an.portfolio_returns(an.daily_returns(prices), weights)
    assert result.tolist() == pytest.approx([0.06, -0.02, -0.02])


def test_portfolio_matches_rupee_by_rupee_rebalancing(prices):
    """Buy units, value them next day, sell everything, buy again at target weights."""
    money = 1000.0
    values = []
    for today in range(1, len(prices)):
        units_a = 0.6 * money / prices["A"].iloc[today - 1]
        units_b = 0.4 * money / prices["B"].iloc[today - 1]
        money = units_a * prices["A"].iloc[today] + units_b * prices["B"].iloc[today]
        values.append(money)
    result = an.analyse_portfolio(prices, {"A": 0.6, "B": 0.4}, 252)
    assert (result.wealth["Portfolio"].iloc[1:] * 10).tolist() == pytest.approx(values)


def test_weights_follow_ticker_names_not_order():
    assert an.check_weights({"B": 0.3, "A": 0.7}, ["A", "B"]).tolist() == [0.7, 0.3]


@pytest.mark.parametrize(
    "weights",
    [{"A": 0.5, "B": 0.4}, {"A": 1.2, "B": -0.2}, {"A": 1.0}, {"A": 0.5, "B": 0.3, "C": 0.2}, {"A": np.nan, "B": 1.0}],
)
def test_bad_weights_are_rejected(weights):
    with pytest.raises(ValueError, match="Weights"):
        an.check_weights(weights, ["A", "B"])


def test_configured_weights_are_valid():
    an.check_weights(config.WEIGHTS, list(config.TICKERS))


# --- Annualisation ---


def test_annualised_return_by_hand():
    # Half a year (2 of 4 days) at +10% in total: 1.10^2 - 1 = 21%.
    assert an.annualised_return(series([0.10, 0.0]), days_per_year=4) == pytest.approx(0.21)


def test_annualised_return_uses_compounding():
    # +50% then -50% leaves 75, not 100.
    assert an.annualised_return(series([0.5, -0.5]), days_per_year=2) == pytest.approx(-0.25)


def test_annualised_volatility_by_hand():
    # Mean 0; squares add to 0.0020; 0.0020/3 = 0.000667; root = 2.582%; x root 252 = 40.99%.
    values = [0.01, -0.01, 0.03, -0.03]
    result = an.annualised_volatility(series(values), 252)
    assert result == pytest.approx(0.409878, abs=1e-6)
    assert result == pytest.approx(statistics.stdev(values) * 252**0.5)


# --- Covariance and correlation ---


def test_covariance_and_correlation_by_hand():
    # A deviates -1%, 0, +1%; B deviates -2%, +1%, +1%. Products add to 0.0003; /2 = 0.00015.
    returns = pd.DataFrame({"A": [0.00, 0.01, 0.02], "B": [-0.01, 0.02, 0.02]})
    covariance = an.annualised_covariance(returns, 252)
    assert covariance.loc["A", "B"] == pytest.approx(0.00015 * 252)
    assert covariance.loc["A", "A"] == pytest.approx(0.0001 * 252)
    assert covariance.loc["B", "B"] == pytest.approx(0.0003 * 252)
    # 0.00015 / (0.01 * 0.0173205) = 0.8660
    assert returns.corr().loc["A", "B"] == pytest.approx(0.8660254)


# --- Cumulative performance and drawdown ---


def test_wealth_index_starts_at_100():
    wealth = an.wealth_index(series([0.10, -0.50]), pd.Timestamp("2023-12-31"))
    assert wealth.tolist() == pytest.approx([100, 110, 55])


def test_max_drawdown_by_hand():
    result = an.max_drawdown(pd.Series([100, 120, 90, 130], index=DATES, dtype=float))
    assert result.size == pytest.approx(-0.25)
    assert (result.peak, result.trough, result.recovery) == (DATES[1], DATES[2], DATES[3])


def test_fall_on_the_first_day_counts():
    wealth = an.wealth_index(series([-0.10, 0.05]), pd.Timestamp("2023-12-31"))
    result = an.max_drawdown(wealth)
    assert result.size == pytest.approx(-0.10)
    assert result.peak == pd.Timestamp("2023-12-31") and result.recovery is None


def test_rising_series_has_no_drawdown():
    result = an.max_drawdown(series([100, 101, 102]))
    assert result.size == 0 and result.trough is None


# --- Risk contributions ---


def test_risk_contributions_by_hand():
    # Volatilities 20% and 30%, covariance 0.01, half in each.
    # Variance = 0.25*0.04 + 0.25*0.09 + 2*0.25*0.01 = 0.0375. A brings 0.0125 of it: one third.
    names = ["A", "B"]
    covariance = pd.DataFrame([[0.04, 0.01], [0.01, 0.09]], index=names, columns=names)
    result = an.risk_contributions(covariance, pd.Series([0.5, 0.5], index=names))
    assert result["share_of_risk"].tolist() == pytest.approx([1 / 3, 2 / 3])
    assert result["risk_contribution"].sum() == pytest.approx(0.0375**0.5)
    assert result["volatility"].tolist() == pytest.approx([0.20, 0.30])


def test_a_hedge_has_a_negative_contribution():
    # Unequal weights. Variance = 0.64*0.04 + 0.04*0.01 - 2*0.16*0.01 = 0.0228.
    # A: 0.8*(0.032 - 0.002) = 0.0240. B: 0.2*(-0.008 + 0.002) = -0.0012.
    names = ["A", "B"]
    covariance = pd.DataFrame([[0.04, -0.01], [-0.01, 0.01]], index=names, columns=names)
    result = an.risk_contributions(covariance, pd.Series([0.8, 0.2], index=names))
    assert result["share_of_risk"].tolist() == pytest.approx([0.0240 / 0.0228, -0.0012 / 0.0228])
    assert result.loc["B", "risk_contribution"] < 0


def test_zero_risk_portfolio_is_rejected():
    covariance = pd.DataFrame([[0.0]], index=["A"], columns=["A"])
    with pytest.raises(ValueError, match="zero"):
        an.risk_contributions(covariance, pd.Series([1.0], index=["A"]))


def test_two_routes_to_portfolio_volatility_agree():
    """Volatility of the daily portfolio series must equal the covariance-matrix answer."""
    random = np.random.default_rng(7)
    returns = random.normal(0.0005, 0.01, (300, 3))
    returns[:, 1] += 0.5 * returns[:, 0]  # make two assets related
    prices = pd.DataFrame(
        100 * np.cumprod(1 + returns, axis=0), columns=list("ABC"), index=pd.date_range("2020-01-01", periods=300)
    )
    result = an.analyse_portfolio(prices, {"A": 0.5, "B": 0.3, "C": 0.2}, 252)
    direct = result.performance.loc["Portfolio", "annualised_volatility"]
    assert result.risk["risk_contribution"].sum() == pytest.approx(direct, rel=1e-10)


# --- Look-ahead bias ---


def test_changing_the_future_does_not_change_the_past(prices):
    before = an.analyse_portfolio(prices, {"A": 0.6, "B": 0.4}, 252)
    changed = prices.copy()
    changed.iloc[-1] = [500, 1]
    after = an.analyse_portfolio(changed, {"A": 0.6, "B": 0.4}, 252)
    pd.testing.assert_frame_equal(before.returns.iloc[:-1], after.returns.iloc[:-1])
    pd.testing.assert_frame_equal(before.wealth.iloc[:-1], after.wealth.iloc[:-1])
    pd.testing.assert_series_equal(
        an.drawdowns(before.wealth["Portfolio"]).iloc[:-1], an.drawdowns(after.wealth["Portfolio"]).iloc[:-1]
    )
