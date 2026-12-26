"""Use the dashboard like a visitor: click, type and read what appears."""

from pathlib import Path

import pytest
import streamlit as st
from market import CALENDAR, Market, install
from streamlit.testing.v1 import AppTest

from risklens import backtesting as _bt, config, risk_models as _rm
from risklens.analytics import analyse_portfolio

_ORIG_UNCERTAINTY = _rm.sampling_uncertainty
_ORIG_RUN_TESTS = _bt.run_tests
_ORIG_ES_BACKTEST = _bt.es_backtest
from risklens.outputs import publish
from risklens.stage4 import OUTPUT_FILES, analyse, save_stage4

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["Overview", "Performance", "VaR and ES", "Stress tests", "Backtest", "Method and reports"]


@pytest.fixture
def market() -> Market:
    return Market()


@pytest.fixture
def app(market, monkeypatch, tmp_path) -> AppTest:
    from risklens import backtesting, risk_models

    # Keep UI flow tests fast while unit tests in test_risk_models/test_backtesting keep full draws.
    monkeypatch.setattr(risk_models, "sampling_uncertainty",
                        lambda r, w, c, draws=200, seed=2026: _ORIG_UNCERTAINTY(r, w, c, draws=200, seed=seed))
    monkeypatch.setattr(backtesting, "run_tests",
                        lambda h, p, draws=200, seed=2026: _ORIG_RUN_TESTS(h, p, draws=200, seed=seed))
    monkeypatch.setattr(backtesting, "es_backtest",
                        lambda a, draws=200, seed=2026: _ORIG_ES_BACKTEST(a, draws=200, seed=seed))

    st.cache_data.clear()
    verified = install(market, monkeypatch, tmp_path)
    backtests, stresses = analyse(verified, analyse_portfolio(verified, config.WEIGHTS, 252))
    publish(config.STAGE4_FOLDER, OUTPUT_FILES, lambda folder: save_stage4(backtests, stresses, folder))
    page = AppTest.from_file(APP, default_timeout=120).run()
    assert not page.exception
    return page


def click(app: AppTest, key: str) -> None:
    app.button(key=key).click().run()
    assert not app.exception


def add(app: AppTest, symbol: str) -> None:
    app.session_state["search"] = symbol
    click(app, "add")


def build(app: AppTest, *symbols: str) -> None:
    """Replace the whole selection and apply equal weights."""
    for ticker in list(app.session_state["assets"]):
        click(app, f"remove_{ticker}")
    for symbol in symbols:
        add(app, symbol)
    click(app, "equal")
    click(app, "apply")


def open_page(app: AppTest, name: str) -> str:
    app.session_state["page"] = name
    app.run()
    assert not app.exception
    return " ".join(str(e.value) for kind in (app.markdown, app.caption, app.warning, app.error, app.info) for e in kind)


def cards(app: AppTest) -> dict[str, str]:
    return {card.label: card.value for card in app.metric}


def test_every_page_opens_with_the_original_portfolio(app):
    assert app.session_state["assets"] == list(config.TICKERS)
    for name in PAGES:
        text = open_page(app, name)
        assert "Original portfolio:" in text and not app.error


def test_apply_is_blocked_until_the_total_is_100(app):
    before = cards(app)
    app.number_input(key="allocation_TCS.NS").set_value(35.0).run()
    assert app.button(key="apply").disabled
    assert "115.00%" in app.warning[0].value and "Remove 15.00" in app.warning[0].value
    assert cards(app) == before
    app.number_input(key="allocation_GOLDBEES.NS").set_value(5.0).run()
    assert not app.button(key="apply").disabled and not app.warning
    assert cards(app) == before  # nothing changes until Apply is selected
    click(app, "apply")
    assert cards(app) != before
    assert app.session_state["applied"]["weights"]["TCS.NS"] == pytest.approx(0.35)


def test_too_few_assets_block_apply(app):
    for ticker in list(config.TICKERS)[1:]:
        click(app, f"remove_{ticker}")
    assert app.button(key="apply").disabled and "at least 2" in app.warning[0].value


def test_same_stock_cannot_be_added_twice(app):
    add(app, "TCS")
    assert "already in the portfolio" in app.warning[0].value
    assert app.session_state["assets"] == list(config.TICKERS)


def test_custom_portfolio_on_every_page(app):
    original = cards(app)
    build(app, "INFY", "ITC", "NIFTYBEES")
    assert app.session_state["applied"]["weights"] == pytest.approx({"INFY.NS": 1 / 3, "ITC.NS": 1 / 3, "NIFTYBEES.NS": 1 / 3}, abs=1e-4)
    assert cards(app) != original
    for name in PAGES:
        assert "Custom portfolio:" in open_page(app, name)
        assert "HDFC Bank" not in " ".join(m.value for m in app.markdown if "portfolio:" in m.value)
    click(app, "reset")
    open_page(app, "Overview")
    assert cards(app) == original


def test_refused_data_keeps_the_previous_portfolio(app):
    before = cards(app)
    build(app, "EMAMILTD", "INFY")
    assert "was not applied" in app.error[0].value
    assert any("Yahoo returned no prices" in m.value for m in app.markdown)
    assert cards(app) == before
    assert app.session_state["applied"]["weights"] == config.WEIGHTS


def test_large_move_needs_an_explicit_decision(app, market):
    day = CALENDAR[300]
    market.truth_change["INFY.NS"] = lambda p: p.where(p.index < day, p * 0.65)
    build(app, "INFY", "ITC")
    assert "was not applied" in app.error[0].value
    assert app.button(key="accept").disabled
    app.checkbox(key="reviewed").check().run()
    click(app, "accept")
    assert not app.error and set(app.session_state["applied"]["weights"]) == {"INFY.NS", "ITC.NS"}
    assert "you confirmed 1 large" in app.warning[0].value


def test_baseline_is_never_shown_as_the_custom_portfolios_backtest(app):
    build(app, "INFY", "ITC")
    text = open_page(app, "Backtest")
    assert "Kupiec" not in text  # nothing is shown before the user asks for a backtest
    click(app, "run_backtest")
    assert "NEW BACKTEST: INFY 50%, ITC 50%" in " ".join(m.value for m in app.markdown)
    assert not app.error

    app.session_state["which_backtest"] = "Original portfolio (saved baseline)"
    app.run()
    assert "do NOT apply to your current portfolio" in app.error[0].value
    assert "BASELINE: HDFC Bank 20%" in " ".join(m.value for m in app.markdown)


def test_new_portfolio_does_not_inherit_the_last_backtest(app):
    open_page(app, "Backtest")
    click(app, "run_backtest")
    assert "Kupiec" in " ".join(m.value for m in app.markdown)
    build(app, "INFY", "ITC")
    assert "Kupiec" not in " ".join(m.value for m in app.markdown)


def test_missing_data_gives_instructions(app):
    config.CLEAN_FILE.unlink()
    app.run()
    assert not app.exception and "run_stage1.py" in app.error[0].value
    assert not app.metric


def test_missing_baseline_does_not_break_the_page(app):
    (config.STAGE4_FOLDER / "record.json").unlink()
    app.session_state["which_backtest"] = "Original portfolio (saved baseline)"
    assert "run_stage4.py" in open_page(app, "Backtest")
