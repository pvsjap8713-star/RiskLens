"""Test the clean-data gate and the saved Stage 2 reports."""

import numpy as np
import pandas as pd
import pytest

from risklens.analytics import analyse_portfolio
from risklens.clean_data import load_clean_prices, save_clean_prices
from risklens.portfolio_report import OUTPUT_FILES, save_results

INPUTS = {"tickers": ["A", "B"], "start": "2024-01-01", "large_move_limit": 0.20}


@pytest.fixture
def prices() -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=5, name="Date")
    return pd.DataFrame({"A": [100, 102, 99, 103, 104], "B": [50, 49, 51, 50.5, 52]}, index=dates, dtype=float)


def test_saved_clean_prices_load_back(prices, tmp_path):
    file = tmp_path / "clean.csv"
    save_clean_prices(prices, file, INPUTS)
    pd.testing.assert_frame_equal(load_clean_prices(file, INPUTS), prices, check_freq=False)


def test_missing_clean_file_stops(tmp_path):
    with pytest.raises(ValueError, match="run_stage1"):
        load_clean_prices(tmp_path / "clean.csv", INPUTS)


def test_clean_file_without_a_record_stops(prices, tmp_path):
    file = tmp_path / "clean.csv"
    prices.to_csv(file)
    with pytest.raises(ValueError, match="No validated"):
        load_clean_prices(file, INPUTS)


def test_changed_settings_make_clean_prices_outdated(prices, tmp_path):
    file = tmp_path / "clean.csv"
    save_clean_prices(prices, file, INPUTS)
    with pytest.raises(ValueError, match="outdated.*start"):
        load_clean_prices(file, INPUTS | {"start": "2023-01-01"})


def test_edited_clean_file_stops(prices, tmp_path):
    file = tmp_path / "clean.csv"
    save_clean_prices(prices, file, INPUTS)
    file.write_text(file.read_text(encoding="utf-8").replace("103.0", "109.0"), encoding="utf-8")
    with pytest.raises(ValueError, match="edited"):
        load_clean_prices(file, INPUTS)


def test_invalid_prices_are_never_accepted(prices, tmp_path):
    prices.iloc[2, 0] = np.nan
    file = tmp_path / "clean.csv"
    save_clean_prices(prices, file, INPUTS)
    with pytest.raises(ValueError, match="missing_price"):
        load_clean_prices(file, INPUTS)


def test_reports_are_saved_with_matching_numbers(prices, tmp_path):
    analysis = analyse_portfolio(prices, {"A": 0.5, "B": 0.5}, 252)
    save_results(analysis, {"A": "Alpha & Co", "B": "Beta"}, tmp_path)

    assert sorted(f.name for f in tmp_path.iterdir()) == sorted(OUTPUT_FILES)
    saved = pd.read_csv(tmp_path / "performance.csv", index_col="asset")
    assert saved.loc["Portfolio", "annualised_volatility"] == pytest.approx(
        analysis.performance.loc["Portfolio", "annualised_volatility"]
    )
    page = (tmp_path / "portfolio_report.html").read_text(encoding="utf-8")
    assert "Alpha &amp; Co" in page and "Limitations" in page
    assert page.count('class="plotly-graph-div"') == 4
    assert f"{analysis.performance.loc['Portfolio', 'max_drawdown']:.1%}" in page
    assert "Alpha & Co" in (tmp_path / "portfolio_summary.md").read_text(encoding="utf-8")
