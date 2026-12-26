"""Test the saved-file rules without using the internet."""

import pandas as pd
import pytest

from risklens import data_loader
from risklens.data_loader import check_date_boundaries, load_prices

START, END = "2024-01-01", "2024-01-11"  # END is excluded


@pytest.fixture
def downloads(monkeypatch):
    """Replace the real download with a fake one and record each call."""
    calls = []

    def fake_download(tickers, start, end):
        calls.append((tuple(tickers), start, end))
        dates = pd.date_range(start, end, inclusive="left", name="Date")
        return pd.DataFrame({t: [100.1 + i / 3 for i in range(len(dates))] for t in tickers}, index=dates)

    monkeypatch.setattr(data_loader, "download_prices", fake_download)
    return calls


def test_same_request_reuses_the_file(downloads, tmp_path):
    file = tmp_path / "prices.csv"
    first = load_prices(["A", "B"], START, END, file)
    second = load_prices(["A", "B"], START, END, file)
    assert len(downloads) == 1
    pd.testing.assert_frame_equal(first, second, check_exact=True)


def test_ticker_order_does_not_trigger_a_download(downloads, tmp_path):
    file = tmp_path / "prices.csv"
    load_prices(["A", "B"], START, END, file)
    assert list(load_prices(["B", "A"], START, END, file).columns) == ["B", "A"]
    assert len(downloads) == 1


@pytest.mark.parametrize(
    "tickers, start, end",
    [(["A", "C"], START, END), (["A"], START, END), (["A", "B"], "2024-01-02", END), (["A", "B"], START, "2024-01-12")],
)
def test_changed_request_downloads_again_and_keeps_old_file(downloads, tmp_path, tickers, start, end):
    file = tmp_path / "prices.csv"
    load_prices(["A", "B"], START, END, file)
    old_content = file.read_bytes()
    prices = load_prices(tickers, start, end, file)
    assert len(downloads) == 2
    assert list(prices.columns) == tickers
    backups = list(tmp_path.glob("*_replaced_*.csv"))
    assert len(backups) == 1 and backups[0].read_bytes() == old_content


def test_file_without_a_record_is_not_trusted(downloads, tmp_path):
    file = tmp_path / "prices.csv"
    file.write_text("Date,A\n2024-01-01,1\n", encoding="utf-8")
    load_prices(["A"], START, END, file)
    assert len(downloads) == 1


def test_edited_raw_file_is_rejected(downloads, tmp_path):
    file = tmp_path / "prices.csv"
    load_prices(["A"], START, END, file)
    file.write_text(file.read_text(encoding="utf-8").replace("100.1", "999.9"), encoding="utf-8")
    with pytest.raises(ValueError, match="edited after download"):
        load_prices(["A"], START, END, file)


def test_end_date_is_excluded():
    inside = pd.DataFrame({"A": 1.0}, index=pd.date_range("2024-01-01", "2024-01-10"))
    check_date_boundaries(inside, START, END)
    outside = pd.DataFrame({"A": 1.0}, index=pd.date_range("2024-01-01", "2024-01-11"))
    with pytest.raises(ValueError, match="outside"):
        check_date_boundaries(outside, START, END)


def test_incomplete_history_is_rejected():
    late = pd.DataFrame({"A": 1.0}, index=pd.date_range("2024-03-01", "2024-06-28"))
    with pytest.raises(ValueError, match="cover only"):
        check_date_boundaries(late, START, "2024-07-01")


@pytest.mark.parametrize(
    "tickers, start, end",
    [([], START, END), (["A", "A"], START, END), (["A"], END, START), (["A"], START, "2999-01-01")],
)
def test_bad_requests_are_rejected(downloads, tmp_path, tickers, start, end):
    with pytest.raises(ValueError):
        load_prices(tickers, start, end, tmp_path / "prices.csv")
    assert downloads == []
