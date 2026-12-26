"""Phase 5 tests: compact laptop-friendly tables, sidebar labels, and full ZIP analytics bundle."""

import io
import zipfile

import pandas as pd
import pytest
from market import Market, install

from risklens import backtest_report, config, risk_report
from risklens.custom_data import prepare_prices
from risklens.dashboard import backtest_portfolio, calculate, sidebar_labels
from risklens.dashboard_report import build_bundle_zip


@pytest.fixture
def verified(monkeypatch, tmp_path) -> pd.DataFrame:
    return install(Market(), monkeypatch, tmp_path)


def test_sidebar_labels_are_compact():
    labels = sidebar_labels(["HDFCBANK.NS", "TCS.NS", "RELIANCE.NS", "SUNPHARMA.NS", "GOLDBEES.NS", "INFY.NS"])
    assert labels["RELIANCE.NS"] == "Reliance"
    assert labels["GOLDBEES.NS"] == "Gold ETF"
    assert labels["INFY.NS"] == "INFY"


def test_compact_tables_preserve_row_counts_and_verdicts(verified):
    results = calculate(prepare_prices(list(config.WEIGHTS), verified).prices, config.WEIGHTS)
    bt_analysis = backtest_portfolio(results)

    cov = backtest_report.compact_coverage_table(bt_analysis)
    assert len(cov) == len(backtest_report.coverage_table(bt_analysis))
    assert "Binom p" in cov.columns and "Verdict" in cov.columns

    clust = backtest_report.compact_clustering_table(bt_analysis)
    assert len(clust) == len(backtest_report.clustering_table(bt_analysis))
    assert list(clust.columns) == ["Conf.", "Window", "Model", "Pairs", "After quiet", "After exc.", "Indep. p", "CC p", "Verdict"]

    unc = risk_report.compact_uncertainty_table(results.risk.uncertainty)
    assert len(unc) == len(results.risk.uncertainty)
    assert "VaR 90% CI" in unc.columns and "ES 90% CI" in unc.columns


def test_full_analytics_bundle_zip_contains_active_portfolio_csvs(verified):
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    results = calculate(data.prices, {"INFY.NS": 0.6, "ITC.NS": 0.4})
    bt_analysis = backtest_portfolio(results)

    payload = build_bundle_zip(results, bt_analysis)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = set(archive.namelist())
        expected = {
            "summary_figures.csv", "daily_returns.csv", "performance.csv", "correlation.csv",
            "covariance_annualised.csv", "risk_contributions.csv", "latest_risk.csv", "rolling_risk.csv",
            "crisis_results.csv", "crisis_contributions.csv", "hypothetical_results.csv",
            "backtest_results.csv", "basel_traffic_light.csv", "es_backtest.csv",
        }
        assert expected == names
        perf = pd.read_csv(archive.open("performance.csv"), index_col="asset")
        assert set(perf.index) == {"Portfolio", "INFY.NS", "ITC.NS"}
