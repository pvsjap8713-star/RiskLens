"""Test each cleaning decision on small tables, then the real reference file."""

import numpy as np
import pandas as pd
import pytest

from risklens import config
from risklens.cleaning import clean_prices, load_verified_closes
from risklens.report import write_report
from risklens.validation import find_stale_prices, validate_prices

LIMIT = 0.20


def table(values: dict[str, list], start: str = "2024-01-01") -> pd.DataFrame:
    days = len(next(iter(values.values())))
    return pd.DataFrame(values, index=pd.date_range(start, periods=days), dtype=float)


def nse(*rows: tuple) -> pd.DataFrame:
    """Build verified closes from (date, ticker, close, previous close)."""
    data = [(pd.Timestamp(d), t, c, p, "test_issue", "test reason", "test source") for d, t, c, p in rows]
    return pd.DataFrame(
        data, columns=["date", "ticker", "nse_close", "nse_prev_close", "issue", "reason", "source"]
    )


def clean(raw: pd.DataFrame, verified: pd.DataFrame | None = None, closed: dict | None = None):
    return clean_prices(raw, nse() if verified is None else verified, closed or {}, LIMIT)


def test_stale_prices_are_counted():
    prices = table({"A": [10, 10, 11, 11, 11], "B": [1, 2, np.nan, 2, 3]})
    assert find_stale_prices(prices).to_dict() == {"A": 3, "B": 0}


def test_all_assets_repeating_is_flagged():
    issues = validate_prices(table({"A": [10, 10, 11], "B": [5, 5, 5]}), LIMIT)
    assert issues["check"].tolist() == ["all_prices_repeated"]
    assert issues["date"].iloc[0] == pd.Timestamp("2024-01-02")


def test_raw_table_is_never_modified():
    raw = table({"A": [100, 0, 102]})
    before = raw.copy()
    clean(raw, nse(("2024-01-02", "A", 101, 100)))
    pd.testing.assert_frame_equal(raw, before)


def test_clean_data_passes_through_unchanged():
    raw = table({"A": [100, 101, 102]})
    result = clean(raw)
    assert result.log.empty and result.unresolved.empty
    pd.testing.assert_frame_equal(result.prices, raw, check_names=False, check_freq=False)


def test_missing_price_without_evidence_is_not_filled():
    result = clean(table({"A": [100, np.nan, 102]}))
    assert pd.isna(result.prices["A"].iloc[1])
    assert result.unresolved["check"].tolist() == ["missing_price"]


@pytest.mark.parametrize("bad", [0, -5, np.inf, -np.inf])
def test_impossible_prices_become_missing(bad):
    result = clean(table({"A": [100, bad, 102]}))
    assert pd.isna(result.prices["A"].iloc[1])
    assert result.unresolved["check"].tolist() == ["missing_price"]


def test_verified_price_uses_nse_return_on_adjusted_scale():
    # NSE rose 2% (1000 to 1020). Our adjusted price is 50, so expect 51.
    result = clean(table({"A": [50, np.nan, 52]}), nse(("2024-01-02", "A", 1020, 1000)))
    assert result.prices["A"].iloc[1] == pytest.approx(51)
    assert result.unresolved.empty


def test_verified_price_is_skipped_when_source_is_already_right():
    result = clean(table({"A": [50, 51, 52]}), nse(("2024-01-02", "A", 1020, 1000)))
    assert result.log.empty


def test_missing_session_is_inserted_in_date_order():
    raw = table({"A": [100, 101, 103]}).drop(pd.Timestamp("2024-01-02"))
    result = clean(raw, nse(("2024-01-02", "A", 101, 100)))
    assert result.prices.index.is_monotonic_increasing
    assert result.prices["A"].tolist() == pytest.approx([100, 101, 103])


def test_inserted_session_blocks_assets_without_evidence():
    raw = table({"A": [100, 101, 103], "B": [10, 11, 12]}).drop(pd.Timestamp("2024-01-02"))
    result = clean(raw, nse(("2024-01-02", "A", 101, 100)))
    assert result.unresolved["ticker"].tolist() == ["B"]


def test_large_move_is_kept_but_needs_confirmation():
    raw = table({"A": [100, 70, 71]})
    unconfirmed = clean(raw)
    assert unconfirmed.prices["A"].iloc[1] == 70  # never deleted
    assert unconfirmed.unresolved["check"].tolist() == ["large_move"]
    assert clean(raw, nse(("2024-01-02", "A", 700, 1000))).unresolved.empty


def test_closed_market_day_is_removed():
    result = clean(table({"A": [100, 100, 101]}), closed={"2024-01-02": "holiday"})
    assert pd.Timestamp("2024-01-02") not in result.prices.index
    assert result.log["treatment"].tolist() == ["row removed"]


def test_identical_duplicates_are_merged_and_dates_sorted():
    raw = table({"A": [100, 101, 102]})
    messy = pd.concat([raw.tail(1), raw])
    result = clean(messy)
    assert result.prices["A"].tolist() == [100, 101, 102]
    assert result.unresolved.empty


def test_conflicting_duplicates_stop_the_run():
    raw = table({"A": [100, 101]})
    conflict = pd.concat([raw, raw.tail(1) + 5])
    with pytest.raises(ValueError, match="Conflicting"):
        clean(conflict)


def test_corrections_outside_the_period_are_ignored():
    raw = table({"A": [100, 101]})
    result = clean(raw, nse(("2023-12-31", "A", 99, 98), ("2024-01-03", "A", 102, 101)))
    assert len(result.prices) == 2 and result.log.empty


# --- Checks on the project's real reference file ---


def test_reference_file_is_consistent():
    verified = load_verified_closes(config.VERIFIED_FILE)
    moves = verified["nse_close"] / verified["nse_prev_close"] - 1
    assert moves.abs().max() < LIMIT
    assert verified["source"].str.startswith("https://nsearchives.nseindia.com/").all()
    closed = pd.to_datetime(list(config.NON_TRADING_DATES))
    assert not verified["date"].isin(closed).any()


def test_goldbees_december_2019_is_repaired():
    raw = pd.DataFrame(
        {"GOLDBEES.NS": [33.596001, 0.3355, 0.3365, 33.650002]},
        index=pd.to_datetime(["2019-12-18", "2019-12-19", "2019-12-20", "2019-12-23"]),
    )
    result = clean(raw, load_verified_closes(config.VERIFIED_FILE))
    assert result.prices["GOLDBEES.NS"].tolist() == pytest.approx([33.596, 33.55, 33.65, 33.65], abs=1e-4)
    assert result.unresolved.empty


def test_report_shows_flags_and_status(tmp_path):
    raw = table({"A": [100, np.nan, 102]})
    result = clean(raw)
    file = tmp_path / "report.md"
    write_report(raw, validate_prices(raw, LIMIT), result, file)
    text = file.read_text(encoding="utf-8")
    assert "FAILED" in text and "2024-01-02" in text and "UNRESOLVED" in text


def test_report_works_when_everything_is_resolved(tmp_path):
    raw = table({"A": [50, np.nan, 52]})
    result = clean(raw, nse(("2024-01-02", "A", 1020, 1000)))
    file = tmp_path / "report.md"
    write_report(raw, validate_prices(raw, LIMIT), result, file)
    text = file.read_text(encoding="utf-8")
    assert "PASSED" in text and "added from NSE close" in text
