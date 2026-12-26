"""New assets must be checked against their own NSE prices, or refused."""

import io
import zipfile

import numpy as np
import pandas as pd
import pytest
from market import CALENDAR, Market, install

from risklens import config, custom_data, nse_data
from risklens.custom_data import DataBlocked, prepare_prices, scenarios_for

GAP, HOLIDAY = CALENDAR[300], pd.Timestamp("2023-02-25")  # a Saturday
SUSPECT = pd.Timestamp("2025-05-02")


@pytest.fixture
def market() -> Market:
    return Market()


@pytest.fixture
def verified(market, monkeypatch, tmp_path) -> pd.DataFrame:
    return install(market, monkeypatch, tmp_path)


def damage(market, ticker, change) -> None:
    def apply(table):
        table = table.copy()
        change(table)
        return table
    market.damage[ticker] = apply


# --- What is accepted, and what is repaired ---


def test_good_data_is_used_unchanged(market, verified):
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert data.log.empty and data.warnings == []
    for ticker in ("INFY.NS", "ITC.NS"):
        assert data.prices[ticker].tolist() == pytest.approx(market.truth(ticker).tolist())


def test_original_assets_use_their_verified_prices(verified):
    data = prepare_prices(["TCS.NS", "INFY.NS"], verified)
    assert (data.prices["TCS.NS"] == verified["TCS.NS"]).all()
    assert data.summary["Data check"].tolist() == ["Every date compared with NSE (Stage 1b)", "Automatic checks"]
    assert not (config.CUSTOM_FOLDER / "TCS.NS.csv").exists()


def test_missing_price_comes_from_the_assets_own_nse_close(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index != GAP)))
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert data.prices.loc[GAP, "INFY.NS"] == pytest.approx(market.truth("INFY.NS")[GAP])
    assert data.log[["asset", "date", "treatment"]].values.tolist() == [["INFY", GAP, "added from NSE close"]]


def test_row_on_a_closed_day_is_removed(market, verified):
    market.damage["INFY.NS"] = lambda t: pd.concat([t, t.iloc[[290]].set_axis([HOLIDAY])]).sort_index().rename_axis("Date")
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert HOLIDAY not in data.prices.index
    assert data.log["treatment"].tolist() == ["row removed"]


def test_wrong_close_on_a_suspect_date_is_corrected(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index != SUSPECT, t["close"] * 1.01)))
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert data.prices["INFY.NS"].tolist() == pytest.approx(market.truth("INFY.NS").tolist())
    assert data.log["asset"].tolist() == ["INFY"]  # ITC was right on that date and is left alone


def test_split_applied_twice_is_repaired(market, verified):
    """The error found in GOLDBEES, NIFTYBEES and BANKBEES: two days 10 times too small."""
    wrong = CALENDAR[400:402]
    damage(market, "NIFTYBEES.NS", lambda t: t.__setitem__("close", t["close"].where(~t.index.isin(wrong), t["close"] / 10)))
    data = prepare_prices(["NIFTYBEES.NS", "ITC.NS"], verified)
    assert data.prices["NIFTYBEES.NS"].tolist() == pytest.approx(market.truth("NIFTYBEES.NS").tolist())
    assert data.log["date"].tolist() == list(wrong)


# --- What is refused ---


def refuse(tickers, verified, words) -> DataBlocked:
    with pytest.raises(DataBlocked, match=words) as refused:
        prepare_prices(tickers, verified)
    return refused.value


def test_unknown_ticker_is_refused(verified):
    refuse(["EMAMILTD.NS", "INFY.NS"], verified, "EMAMILTD: Yahoo returned no prices")


def test_every_problem_is_reported_together(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index < CALENDAR[-20])))
    assert len(refuse(["EMAMILTD.NS", "INFY.NS"], verified, "suspended").problems) == 2


def test_gap_that_nse_cannot_explain_is_refused(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index != GAP)))
    market.not_traded.add(("INFY", GAP))
    refuse(["INFY.NS", "ITC.NS"], verified, "NSE has no trade")


def test_nothing_is_guessed_when_nse_is_unreachable(market, verified, monkeypatch):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index != GAP)))
    custom_data.load_history("INFY.NS")  # the Yahoo file is already saved
    market.offline = True
    refuse(["INFY.NS", "TCS.NS"], verified, "cannot be verified")


@pytest.mark.parametrize("bad", [0, -5, np.inf])
def test_impossible_prices_are_refused(market, verified, bad):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index != GAP, bad)))
    refuse(["INFY.NS", "ITC.NS"], verified, "zero, negative or infinite")


def test_too_many_gaps_are_refused(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(np.arange(len(t)) % 20 != 5)))
    refuse(["INFY.NS", "ITC.NS"], verified, "too many to verify")


def test_short_history_is_refused(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index >= CALENDAR[300])))
    refuse(["INFY.NS", "ITC.NS"], verified, "INFY has the shortest history")


def test_later_listing_shortens_the_common_period(market, verified):
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index >= CALENDAR[100])))
    data = prepare_prices(["INFY.NS", "ITC.NS"], verified)
    assert data.prices.index[0] == CALENDAR[100]
    assert "history starts" in data.warnings[0]


def test_lasting_disagreement_with_nse_is_refused(market, verified, monkeypatch):
    """Yahoo shows +30% where NSE shows a normal day, and the level never returns: not a simple error."""
    damage(market, "INFY.NS", lambda t: t.__setitem__("close", t["close"].where(t.index < GAP, t["close"] * 1.3)))
    real = market.official

    def other_moves(day):
        table = real(day).copy()
        if day >= GAP:  # NSE's daily returns differ from Yahoo's after the event
            table.loc["INFY", "close"] = table.loc["INFY", "previous_close"] * 1.004
        return table

    monkeypatch.setattr(custom_data, "official_closes", other_moves)
    refuse(["INFY.NS", "ITC.NS"], verified, "demerger")


def test_edited_download_is_refused(verified):
    prepare_prices(["INFY.NS", "ITC.NS"], verified)
    file = config.CUSTOM_FOLDER / "INFY.NS.csv"
    file.write_text(file.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    refuse(["INFY.NS", "ITC.NS"], verified, "was edited")


# --- Large moves need a human decision ---


def crash(prices: pd.Series) -> pd.Series:
    return prices.where(prices.index < GAP, prices * 0.65)


def test_large_move_waits_for_review_and_is_never_changed(market, verified):
    market.truth_change["INFY.NS"] = crash
    refused = refuse(["INFY.NS", "ITC.NS"], verified, "review")
    assert refused.problems == []
    assert refused.moves[["asset", "date"]].values.tolist() == [["INFY", GAP]]
    assert refused.moves["one_day_move"].iloc[0] < -0.30

    data = prepare_prices(["INFY.NS", "ITC.NS"], verified, frozenset({("INFY", f"{GAP:%Y-%m-%d}")}))
    assert data.prices["INFY.NS"].tolist() == pytest.approx(market.truth("INFY.NS").tolist())
    assert "you confirmed 1 large" in data.warnings[0]


def test_a_review_covers_only_the_dates_that_were_shown(market, verified):
    market.truth_change["INFY.NS"] = crash
    with pytest.raises(DataBlocked):
        prepare_prices(["INFY.NS", "ITC.NS"], verified, frozenset({("INFY", "2024-01-01"), ("ITC", f"{GAP:%Y-%m-%d}")}))


def test_illiquid_asset_gets_a_warning(market, verified):
    market.truth_change["LIQUIDBEES.NS"] = lambda p: pd.Series(1000.0 + np.arange(len(p)) // 4, index=p.index)
    data = prepare_prices(["LIQUIDBEES.NS", "ITC.NS"], verified)
    assert "unchanged on" in data.warnings[0]


# --- Official returns, symbols and files ---


def test_official_return_with_split_and_dividend_by_hand(monkeypatch):
    day, later = pd.Timestamp("2024-01-02"), pd.Timestamp("2024-06-03")
    closes = pd.DataFrame({"close": [51.0], "previous_close": [100.0]}, index=["INFY"])
    monkeypatch.setattr(custom_data, "official_closes", lambda _: closes)
    history = pd.DataFrame({"close": 1.0, "dividend": 0.0, "split": 0.0}, index=[day, later])
    assert custom_data.official_return("INFY.NS", day, history) == pytest.approx(-0.49)
    history.loc[day, "split"] = 2.0  # 1 share at 100 became 2 shares at 51: really +2%
    assert custom_data.official_return("INFY.NS", day, history) == pytest.approx(0.02)
    history.loc[day, ["split", "dividend"]] = [0.0, 0.5]
    history.loc[later, "split"] = 4.0  # Yahoo's 0.50 today was 2.00 at the time: 51 / (100 - 2) - 1
    assert custom_data.official_return("INFY.NS", day, history) == pytest.approx(51 / 98 - 1)


def test_former_symbols_are_used_for_old_files():
    assert nse_data.symbol_on("ETERNAL", pd.Timestamp("2024-01-20")) == "ZOMATO"
    assert nse_data.symbol_on("ETERNAL", pd.Timestamp("2025-06-02")) == "ETERNAL"
    assert nse_data.symbol_on("INFY", pd.Timestamp("2019-01-01")) == "INFY"


@pytest.mark.parametrize("text, symbol", [(" infy.ns ", "INFY"), ("M&M", "M&M"), ("bajaj-auto", "BAJAJ-AUTO")])
def test_symbols_are_tidied(text, symbol):
    assert nse_data.clean_symbol(text) == symbol


@pytest.mark.parametrize("text", ["", None, "two words", "../secret", "A" * 30, "INFY;"])
def test_impossible_symbols_are_rejected(text):
    with pytest.raises(ValueError, match="not a valid NSE symbol"):
        nse_data.clean_symbol(text)


@pytest.mark.parametrize("header", ["SYMBOL,SERIES,CLOSE,PREVCLOSE", "TckrSymb,SctySrs,ClsPric,PrvsClsgPric"])
def test_both_nse_file_formats_are_read_once(monkeypatch, tmp_path, header):
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("file.csv", f"{header}\nINFY,EQ,102,100\nINFY,BL,50,100\nNIFTYBOND,GB,9,9\nSMALL,BE,5,4\n")

    class Answer:
        def __init__(self):
            self.content = content.getvalue()

        def raise_for_status(self):
            pass

    calls = []
    monkeypatch.setattr(config, "NSE_FOLDER", tmp_path)
    monkeypatch.setattr(nse_data.requests, "get", lambda *a, **k: calls.append(a) or Answer())
    for _ in range(2):
        table = nse_data.official_closes(pd.Timestamp("2024-01-02"))
    assert len(calls) == 1
    assert table.loc["INFY"].tolist() == [102, 100] and set(table.index) == {"INFY", "SMALL"}


def test_unreachable_nse_is_reported(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise nse_data.requests.ConnectionError("no internet")

    monkeypatch.setattr(config, "NSE_FOLDER", tmp_path)
    monkeypatch.setattr(nse_data.requests, "get", fail)
    with pytest.raises(nse_data.NseUnavailable):
        nse_data.official_closes(pd.Timestamp("2024-01-02"))
    assert list(tmp_path.iterdir()) == []


# --- Scenarios ---


def test_scenarios_for_any_selection():
    weights = {"INFY.NS": 0.5, "GOLDBEES.NS": 0.3, "LIQUIDBEES.NS": 0.2}
    shocks = scenarios_for(weights)
    assert shocks["Everything falls together"] == {"INFY.NS": -0.20, "GOLDBEES.NS": -0.15, "LIQUIDBEES.NS": -0.02}
    assert shocks["Largest holding falls (INFY)"] == {"INFY.NS": -0.25, "GOLDBEES.NS": 0.0, "LIQUIDBEES.NS": 0.0}
    assert scenarios_for(dict.fromkeys(config.TICKERS, 0.2)) is config.HYPOTHETICAL_SHOCKS


# --- Phase 1 regression checks ---


def test_official_return_rejects_non_positive_adjusted_previous_close(monkeypatch):
    day = pd.Timestamp("2024-01-02")
    closes = pd.DataFrame({"close": [50.0], "previous_close": [100.0]}, index=["INFY"])
    monkeypatch.setattr(custom_data, "official_closes", lambda _: closes)
    history = pd.DataFrame({"close": [50.0], "dividend": [100.0], "split": [0.0]}, index=[day])
    with pytest.raises(DataBlocked, match="zero or negative"):
        custom_data.official_return("INFY.NS", day, history)


@pytest.mark.parametrize("error_kind", ["offline", "missing_trade"])
def test_final_large_move_check_blocks_instead_of_crashing(market, verified, monkeypatch, error_kind):
    market.truth_change["INFY.NS"] = crash
    real_return = custom_data.official_return
    calls = 0

    def fail_on_final_check(ticker, day, history):
        nonlocal calls
        calls += 1
        if calls >= 2:
            if error_kind == "offline":
                raise nse_data.NseUnavailable("NSE timed out")
            raise KeyError("INFY")
        return real_return(ticker, day, history)

    monkeypatch.setattr(custom_data, "official_return", fail_on_final_check)
    expected = "cannot be verified" if error_kind == "offline" else "no trade"
    refuse(["INFY.NS", "ITC.NS"], verified, expected)


def test_stage1_repair_counts_shown_instead_of_zero(verified):
    missing_log = prepare_prices(["TCS.NS", "INFY.NS"], verified)
    assert missing_log.summary.loc[missing_log.summary["Asset"] == "TCS", "Prices repaired from NSE"].iloc[0] == "See Stage 1b log"

    config.LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "ticker": ["TCS.NS", "TCS.NS", "ALL"],
        "treatment": ["added from NSE close", "replaced using NSE close", "row removed"],
    }).to_csv(config.LOG_FILE, index=False)
    with_log = prepare_prices(["TCS.NS", "INFY.NS"], verified)
    assert with_log.summary.loc[with_log.summary["Asset"] == "TCS", "Prices repaired from NSE"].iloc[0] == "2"


def test_hybrid_etf_gets_blended_shock():
    shocks = scenarios_for({"HYBRIDETF.NS": 0.5, "INFY.NS": 0.5})
    assert shocks["Broad equity fall"]["HYBRIDETF.NS"] == pytest.approx(-0.05)
    assert shocks["Severe equity crash, gold rises"]["HYBRIDETF.NS"] == pytest.approx(-0.15)
    assert shocks["Everything falls together"]["HYBRIDETF.NS"] == pytest.approx(-0.11)


def test_symbol_changes_has_no_self_loops():
    changes = nse_data.symbol_changes()
    assert not (changes["old_symbol"] == changes["new_symbol"]).any()
