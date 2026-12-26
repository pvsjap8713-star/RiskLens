"""Check VaR and ES against answers worked out by hand or by a different method."""

from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from risklens import risk_models as rm


def returns_of(values) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2020-01-01", periods=len(values)), dtype=float)


@pytest.fixture
def random_returns() -> pd.Series:
    return returns_of(np.random.default_rng(1).normal(0.0005, 0.01, 60))


# --- Historical Simulation ---


def test_historical_by_counting():
    # 101 returns: -5.0%, -4.9%, ... +5.0%. The 1% quantile is the 2nd worst, the 5% quantile the 6th worst.
    window = np.arange(-50, 51) / 1000
    assert rm.historical_var_es(window, 0.99) == pytest.approx((0.049, (0.050 + 0.049) / 2))
    assert rm.historical_var_es(window, 0.95) == pytest.approx((0.045, 0.0475))


def test_historical_quantile_is_interpolated():
    # 5 returns, 10% tail: position 0.1 * 4 = 0.4 of the way from -4% to -2%, so -3.2%.
    window = np.array([0.01, -0.02, 0.03, -0.04, 0.00])
    assert rm.historical_var_es(window, 0.90) == pytest.approx((0.032, 0.040))


def test_historical_does_not_depend_on_order():
    window = np.random.default_rng(3).normal(0, 0.01, 252)
    assert rm.historical_var_es(window, 0.99) == pytest.approx(rm.historical_var_es(np.sort(window), 0.99))


def test_a_window_without_losses_gives_a_negative_var():
    # Negative VaR means the model expects a gain even on a bad day.
    assert rm.historical_var_es(np.full(10, 0.01), 0.99) == pytest.approx((-0.01, -0.01))


# --- Normal distribution ---


def test_normal_against_textbook_values():
    # z = 2.326348 and 1.644854; ES multipliers = 2.665214 and 2.062713.
    var, es = rm.normal_var_es(0.001, 0.02, 0.99)
    assert (var, es) == pytest.approx((2.326348 * 0.02 - 0.001, 2.665214 * 0.02 - 0.001), abs=1e-7)
    var, es = rm.normal_var_es(0.0, 0.02, 0.95)
    assert (var, es) == pytest.approx((1.644854 * 0.02, 2.062713 * 0.02), abs=1e-7)


@pytest.mark.parametrize("confidence", [0.95, 0.99])
def test_normal_es_is_the_average_of_var_over_the_tail(confidence):
    """A second definition of ES, calculated without the density formula."""
    returns = NormalDist(0.0004, 0.012)
    steps = 200_000
    tail = 1 - confidence
    average = -sum(returns.inv_cdf(tail * (i + 0.5) / steps) for i in range(steps)) / steps
    assert rm.normal_var_es(0.0004, 0.012, confidence)[1] == pytest.approx(average, abs=1e-6)


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0, 95, 99])
def test_bad_confidence_is_rejected(confidence):
    with pytest.raises(ValueError, match="Confidence"):
        rm.normal_var_es(0, 0.01, confidence)


# --- EWMA ---


def test_ewma_by_hand():
    # Start: sample variance of +1%, -1% = 0.0002.
    # After +2%: 0.94*0.0002 + 0.06*0.0004 = 0.000212. After -3%: 0.94*0.000212 + 0.06*0.0009 = 0.00025328.
    result = rm.ewma_variances(np.array([0.01, -0.01, 0.02, -0.03]), seed_days=2, decay=0.94)
    assert result.tolist() == pytest.approx([0.0002, 0.000212, 0.00025328])


def test_ewma_reacts_faster_than_equal_weights():
    calm_then_shock = returns_of([0.005, -0.005] * 30 + [-0.05])
    latest = rm.estimate_risk(calm_then_shock, (50,), (0.99,), 0.94).latest.set_index("model")["var"]
    assert latest["EWMA"] > latest["Normal"]


# --- Rolling estimates ---


def test_rolling_matches_manual_windows(random_returns):
    result = rm.estimate_risk(random_returns, (20,), (0.95,), 0.94)
    day = 33
    window = random_returns.iloc[13:33]
    rows = result.rolling[result.rolling["date"] == random_returns.index[day]].set_index("model")

    ordered = sorted(window)  # 20 returns: position 0.05 * 19 = 0.95
    quantile = ordered[0] + 0.95 * (ordered[1] - ordered[0])
    assert rows.loc["Historical", "var"] == pytest.approx(-quantile)
    assert rows.loc["Historical", "es"] == pytest.approx(-ordered[0])
    assert rows.loc["Normal", "var"] == pytest.approx(1.6448536 * window.std() - window.mean(), abs=1e-8)

    variance = random_returns.iloc[:20].var()
    for value in random_returns.iloc[20:33]:
        variance = 0.94 * variance + 0.06 * value**2
    assert rows.loc["EWMA", "var"] == pytest.approx(1.6448536 * variance**0.5, abs=1e-8)


def test_dates_and_row_counts(random_returns):
    result = rm.estimate_risk(random_returns, (20, 40), (0.99, 0.95), 0.94)
    first = result.rolling.groupby("window")["date"].min()
    assert first[20] == random_returns.index[20] and first[40] == random_returns.index[40]
    assert result.rolling["date"].max() == random_returns.index[-1]
    assert len(result.rolling) == (40 + 20) * len(rm.MODELS) * 2
    assert len(result.latest) == 2 * len(rm.MODELS) * 2


def test_todays_return_cannot_affect_todays_estimate(random_returns):
    day = random_returns.index[45]
    changed = random_returns.copy()
    changed[day] = -0.30
    before = rm.estimate_risk(random_returns, (20,), (0.99,), 0.94).rolling
    after = rm.estimate_risk(changed, (20,), (0.99,), 0.94).rolling

    pd.testing.assert_frame_equal(before[before["date"] <= day], after[after["date"] <= day])
    next_day = random_returns.index[46]
    assert (after[after["date"] == next_day]["var"].values > before[before["date"] == next_day]["var"].values).all()


def test_latest_estimate_includes_the_last_return(random_returns):
    changed = random_returns.copy()
    changed.iloc[-1] = -0.30
    before = rm.estimate_risk(random_returns, (20,), (0.99,), 0.94).latest
    after = rm.estimate_risk(changed, (20,), (0.99,), 0.94).latest
    assert (after["var"] > before["var"]).all()


def test_es_is_never_below_var(random_returns):
    rolling = rm.estimate_risk(random_returns, (20, 40), (0.99, 0.95), 0.94).rolling
    assert (rolling["es"] >= rolling["var"] - 1e-12).all()


def test_99_is_never_below_95(random_returns):
    rolling = rm.estimate_risk(random_returns, (20,), (0.99, 0.95), 0.94).rolling
    wide = rolling.pivot(index=["date", "model"], columns="confidence", values=["var", "es"])
    assert (wide["var"][0.99] >= wide["var"][0.95]).all() and (wide["es"][0.99] >= wide["es"][0.95]).all()


def test_too_little_or_broken_data_is_rejected(random_returns):
    with pytest.raises(ValueError, match="At least 61"):
        rm.estimate_risk(random_returns, (60,), (0.99,), 0.94)
    broken = random_returns.copy()
    broken.iloc[5] = np.nan
    with pytest.raises(ValueError, match="missing"):
        rm.estimate_risk(broken, (20,), (0.99,), 0.94)
    with pytest.raises(ValueError, match="date order"):
        rm.estimate_risk(random_returns.iloc[::-1], (20,), (0.99,), 0.94)


# --- Rupees, window comparison and uncertainty ---


def test_rupee_losses_by_hand():
    table = pd.DataFrame({"var": [0.02], "es": [0.025]})
    result = rm.add_rupee_losses(table, 1_000_000)
    assert (result["var_inr"].iloc[0], result["es_inr"].iloc[0]) == pytest.approx((20_000, 25_000))
    with pytest.raises(ValueError, match="positive"):
        rm.add_rupee_losses(table, 0)


def test_windows_are_compared_on_common_dates(random_returns):
    rolling = rm.estimate_risk(random_returns, (20, 40), (0.99,), 0.94).rolling
    comparison = rm.compare_windows(rolling)
    assert (comparison["days"] == 20).all()
    late = rolling.query("window == 20 and model == 'Normal'").iloc[-20:]
    row = comparison.query("window == 20 and model == 'Normal'").iloc[0]
    assert row["average_var"] == pytest.approx(late["var"].mean())


def test_uncertainty_counts_and_is_repeatable():
    returns = returns_of(np.random.default_rng(5).normal(0, 0.01, 600))
    first = rm.sampling_uncertainty(returns, (252, 500), (0.99,), draws=300)
    second = rm.sampling_uncertainty(returns, (252, 500), (0.99,), draws=300)
    pd.testing.assert_frame_equal(first, second)
    assert first["expected_tail_days"].tolist() == pytest.approx([2.52, 5.0])
    assert first["days_in_es"].tolist() == [3, 5]
    assert (first["var_low"] <= first["var"]).all() and (first["var"] <= first["var_high"]).all()
