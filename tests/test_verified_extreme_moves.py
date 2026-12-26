"""Regression tests for evidence-based extreme-move verification (Requirement 6).

Tests:
- Bandhan Bank 23 Mar 2020 (-25.02%) and 26 Mar 2020 (+39.32%) verified in reference CSV
- Verified genuine COVID crashes and rebounds are retained unchanged across risk calculations
- Confirmed corporate-action effects and data errors remain blocked
- Unresolved large moves remain blocked (never asking users to blindly certify exchange data)
- Fabricated price spikes, bad split adjustments, demerger discontinuities, and missing NSE rows stay blocked
"""

import numpy as np
import pandas as pd
import pytest

from risklens import analytics, custom_data, nse_data, risk_models


def _base_calendar(days: int = 800) -> pd.DatetimeIndex:
    return pd.bdate_range("2019-01-01", periods=days)


def _history_from_closes(dates: pd.DatetimeIndex, closes: list[float], splits=None, dividends=None) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "close": closes,
            "dividend": dividends if dividends is not None else [0.0] * len(dates),
            "split": splits if splits is not None else [0.0] * len(dates),
        },
        index=pd.DatetimeIndex(dates, name="Date"),
    )


def test_bandhanbnk_covid_moves_are_audited_and_accepted():
    registry = custom_data.load_verified_extreme_moves()
    bandhan = registry[registry["ticker"] == "BANDHANBNK.NS"].set_index("date")
    assert "2018-10-01" in bandhan.index
    assert "2020-03-23" in bandhan.index
    assert "2020-03-26" in bandhan.index
    assert bandhan.loc["2018-10-01", "verification_result"] == "verified_market_move"
    assert bandhan.loc["2018-10-01", "recorded_return"] == pytest.approx(-0.200000, abs=1e-4)
    assert bandhan.loc["2020-03-23", "verification_result"] == "verified_market_move"
    assert bandhan.loc["2020-03-26", "verification_result"] == "verified_market_move"
    assert bandhan.loc["2020-03-23", "recorded_return"] == pytest.approx(-0.250216, abs=1e-4)
    assert bandhan.loc["2020-03-26", "recorded_return"] == pytest.approx(0.393215, abs=1e-4)
    assert "BhavCopy" in bandhan.loc["2020-03-23", "source"] or "bhav.csv" in bandhan.loc["2020-03-23", "source"]

    large = pd.DataFrame(
        {
            "asset": ["BANDHANBNK", "BANDHANBNK"],
            "date": pd.to_datetime(["2020-03-23", "2020-03-26"]),
            "one_day_move": [-0.2502, 0.3932],
        }
    )
    records, info, blocking = custom_data.classify_large_moves("BANDHANBNK.NS", large, registry)
    assert blocking == []
    assert len(records) == 2
    assert len(info) == 1
    assert "independently verified" in info[0]
    assert "23 Mar 2020" in info[0] and "26 Mar 2020" in info[0]


def test_verified_tail_events_remain_unchanged_in_risk_metrics():
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2020-02-03", periods=255)
    closes = [200.0]
    for i in range(1, len(dates)):
        if dates[i] == pd.Timestamp("2020-03-23"):
            closes.append(closes[-1] * (1.0 - 0.250216))
        elif dates[i] == pd.Timestamp("2020-03-26"):
            closes.append(closes[-1] * (1.0 + 0.393215))
        else:
            step = float(np.clip(rng.normal(0.0002, 0.008), -0.025, 0.025))
            closes.append(closes[-1] * (1.0 + step))

    prices = pd.DataFrame({"BANDHANBNK.NS": closes}, index=dates)
    rets = analytics.daily_returns(prices)["BANDHANBNK.NS"]
    # Exact crash and rebound preserved — never capped or smoothed.
    assert rets.loc[pd.Timestamp("2020-03-23")] == pytest.approx(-0.250216, rel=1e-9)
    assert rets.loc[pd.Timestamp("2020-03-26")] == pytest.approx(0.393215, rel=1e-9)

    est_with = risk_models.estimate_risk(rets, (252,), (0.99, 0.95), 0.94)
    rets_no_crash = rets.drop(index=pd.Timestamp("2020-03-23"))
    est_without = risk_models.estimate_risk(rets_no_crash, (252,), (0.99, 0.95), 0.94)
    es_with = float(est_with.latest.query("model == 'Historical' and confidence == 0.99")["es"].iloc[0])
    es_without = float(est_without.latest.query("model == 'Historical' and confidence == 0.99")["es"].iloc[0])
    # Genuine -25.02% crash must materially raise Historical 99% Expected Shortfall.
    assert es_with > es_without * 3.0


def test_registry_mismatch_corporate_action_error_and_unresolved_are_blocked():
    registry = pd.DataFrame([
        {
            "ticker": "TESTCO.NS", "date": "2020-03-23", "recorded_return": -0.25,
            "nse_close": 150.0, "nse_prev_close": 200.0, "source": "nse",
            "verification_result": "verified_market_move",
            "corporate_action_assessment": "none", "notes": "", "reviewed_at": "2026-12-26",
        },
        {
            "ticker": "DEMERG.NS", "date": "2023-07-20", "recorded_return": -0.35,
            "nse_close": 130.0, "nse_prev_close": 200.0, "source": "nse",
            "verification_result": "confirmed_corporate_action",
            "corporate_action_assessment": "Unadjusted demerger discontinuity", "notes": "", "reviewed_at": "2026-12-26",
        },
        {
            "ticker": "BADERR.NS", "date": "2022-05-10", "recorded_return": -0.45,
            "nse_close": 110.0, "nse_prev_close": 200.0, "source": "nse",
            "verification_result": "confirmed_data_error",
            "corporate_action_assessment": "n/a", "notes": "Bad vendor print", "reviewed_at": "2026-12-26",
        },
    ])

    # 1. Return mismatch vs audited record -> blocked!
    _, _, block_mismatch = custom_data.classify_large_moves(
        "TESTCO.NS",
        pd.DataFrame({"asset": ["TESTCO"], "date": [pd.Timestamp("2020-03-23")], "one_day_move": [-0.40]}),
        registry,
    )
    assert len(block_mismatch) == 1 and "differs from the independently reviewed return" in block_mismatch[0]

    # 2. Confirmed corporate action -> blocked!
    _, _, block_ca = custom_data.classify_large_moves(
        "DEMERG.NS",
        pd.DataFrame({"asset": ["DEMERG"], "date": [pd.Timestamp("2023-07-20")], "one_day_move": [-0.35]}),
        registry,
    )
    assert len(block_ca) == 1 and "corporate-action" in block_ca[0]

    # 3. Confirmed data error -> blocked!
    _, _, block_err = custom_data.classify_large_moves(
        "BADERR.NS",
        pd.DataFrame({"asset": ["BADERR"], "date": [pd.Timestamp("2022-05-10")], "one_day_move": [-0.45]}),
        registry,
    )
    assert len(block_err) == 1 and "confirmed data error" in block_err[0]

    # 4. Unresolved move (not in registry) -> blocked without asking user to certify!
    _, _, block_unres = custom_data.classify_large_moves(
        "NEWCO.NS",
        pd.DataFrame({"asset": ["NEWCO"], "date": [pd.Timestamp("2024-06-04")], "one_day_move": [-0.24]}),
        registry,
    )
    assert len(block_unres) == 1
    assert "not yet been independently verified" in block_unres[0]
    assert "does not ask users to blindly certify" in block_unres[0]


def test_corrupted_spike_bad_split_demerger_and_missing_nse_are_blocked(monkeypatch):
    dates = pd.bdate_range("2021-01-04", periods=30)
    monkeypatch.setattr(custom_data, "SUSPECT_DATES", [])
    monkeypatch.setattr(custom_data, "symbol_on", lambda sym, day: sym)

    # A) Fabricated/corrupted spike / demerger persistent discontinuity (> MAX_REPAIR_DAYS) -> blocked!
    closes_shift = [100.0] * 10 + [50.0 + i * 0.1 for i in range(20)]
    hist_shift = _history_from_closes(dates, closes_shift)
    monkeypatch.setattr(
        custom_data,
        "official_closes",
        lambda day: pd.DataFrame({"close": [102.0], "previous_close": [100.0]}, index=["SHIFT"]),
    )
    with pytest.raises(custom_data.DataBlocked, match="disagree"):
        custom_data.check_asset("SHIFT.NS", hist_shift, dates)

    # B) Incorrect stock-split adjustment (split=2 in Yahoo, but NSE close stayed 100 -> persistent mismatch)
    closes_split = [100.0] * 10 + [50.0] * 20
    splits = [0.0] * 10 + [2.0] + [0.0] * 19
    hist_split = _history_from_closes(dates, closes_split, splits=splits)
    monkeypatch.setattr(
        custom_data,
        "official_closes",
        lambda day: pd.DataFrame({"close": [100.0], "previous_close": [100.0]}, index=["BADSPL"]),
    )
    with pytest.raises(custom_data.DataBlocked, match="disagree"):
        custom_data.check_asset("BADSPL.NS", hist_split, dates)

    # C) Missing NSE observation on flagged large-move day -> blocked!
    closes_miss = [100.0] * 10 + [70.0] + [70.0] * 19
    hist_miss = _history_from_closes(dates, closes_miss)
    monkeypatch.setattr(
        custom_data,
        "official_closes",
        lambda day: pd.DataFrame({"close": [100.0], "previous_close": [100.0]}, index=["OTHER"]),
    )
    with pytest.raises(custom_data.DataBlocked, match="no trade"):
        custom_data.check_asset("MISS.NS", hist_miss, dates)
