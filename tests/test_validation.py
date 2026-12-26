"""Test the checks on tiny tables whose answers we can work out by hand."""

import pandas as pd
import pytest

from risklens.validation import simple_returns, validate_prices


def make_prices(values: list) -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.DataFrame({"TEST": values}, index=dates, dtype=float)


def test_simple_return_by_hand():
    returns = simple_returns(make_prices([100, 110, 99]))["TEST"]
    assert pd.isna(returns.iloc[0])
    assert returns.iloc[1] == pytest.approx(0.10)
    assert returns.iloc[2] == pytest.approx(-0.10)


def test_clean_data_has_no_issues():
    assert validate_prices(make_prices([100, 101, 102]), 0.20).empty


def test_missing_price_is_found():
    issues = validate_prices(make_prices([100, None, 102]), 0.20)
    assert issues["check"].tolist() == ["missing_price"]


def test_unadjusted_split_is_flagged():
    issues = validate_prices(make_prices([1000, 500, 505]), 0.20)
    assert issues["check"].tolist() == ["large_move"]
    assert issues["value"].iloc[0] == pytest.approx(-0.50)


def test_zero_price_is_found():
    issues = validate_prices(make_prices([100, 0, 100]), 0.20)
    assert "non_positive_price" in issues["check"].tolist()


def test_duplicate_date_is_found():
    prices = make_prices([100, 101])
    doubled = pd.concat([prices, prices.tail(1)])
    assert "duplicate_date" in validate_prices(doubled, 0.20)["check"].tolist()


def test_empty_table_is_rejected():
    with pytest.raises(ValueError):
        validate_prices(pd.DataFrame(), 0.20)
