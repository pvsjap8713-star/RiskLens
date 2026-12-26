"""RiskLens dashboard. Run: python -m streamlit run app.py

This file only arranges the page. All calculations are in the risklens package.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from risklens import (
    analytics, backtest_report, backtesting, charts, config, portfolio_report, risk_charts, risk_report,
    stage4_charts, stress, stress_report,
)
from risklens.backtest_report import BacktestAnalysis
from risklens.backtesting import common_dates
from risklens.clean_data import load_clean_prices, stage1_inputs
from risklens.custom_data import DataBlocked, prepare_prices
from risklens.data_provider import weekdays_behind
from risklens.dashboard import (
    LiveResults, allocation_problem, allocation_total, backtest_portfolio, calculate,
    describe_allocation, describe_symbol, display_names, equal_percentages, load_baseline, same_allocation,
    sidebar_labels, ticker_to_add, to_weights,
)
from risklens.dashboard_report import (
    NOT_BACKTESTED, assumptions, build_bundle_zip, build_csv, build_report, crisis_table, data_notes, limitations,
)
from risklens.nse_data import symbol_list
from risklens.risk_report import rupees

PAGES = ["Overview", "Performance", "VaR and ES", "Stress tests", "Backtest", "Method and reports"]

st.set_page_config(page_title="RiskLens", page_icon=":material/monitoring:", layout="wide")
st.html("""<style>
.block-container { padding-top: 1.7rem; max-width: 1280px; }
[data-testid="stMetric"] { min-height: 126px; }
[data-testid="stMetricLabel"] p { font-size: 0.86rem; }
[data-testid="stSidebarHeader"] { height: 1.6rem; padding: 0.25rem 0.8rem 0; }
[data-testid="stSidebarUserContent"] { padding: 0.25rem 1rem 1rem; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.5rem; }
[data-testid="stSidebar"] h1 { font-size: 1.4rem; margin: 0 0 0.25rem; padding: 0; line-height: 1.35; }
[data-testid="stSidebar"] h3 { font-size: 0.94rem; margin: 0.35rem 0 0.2rem; padding: 0; line-height: 1.35; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { margin-bottom: 0.15rem; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { margin: 0; font-size: 0.78rem; line-height: 1.35; }
[data-testid="stSidebar"] .stButton button { min-height: 2.1rem; padding: 0.25rem 0.5rem; }
[data-testid="stSidebar"] [data-testid="stNumberInputContainer"] { height: 2.1rem; }
[data-testid="stSidebar"] label p { font-size: 0.8rem; margin-bottom: 0.1rem; line-height: 1.25; }
h1 { letter-spacing: -0.02em; }
</style>""")
state = st.session_state


# --- Small helpers ---


def show(figure: go.Figure, key: str) -> None:
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displaylogo": False})


def table(data: pd.DataFrame) -> None:
    st.dataframe(data, width="stretch", hide_index=True, height="content")


def bullets(items: list[str]) -> None:
    st.markdown("\n".join(f"- {item}" for item in items))


def history_label(text: str = "Historical analysis: what would have happened") -> None:
    st.badge(text, icon=":material/history:", color="gray")


def estimate_label(text: str) -> None:
    st.badge(text, icon=":material/query_stats:", color="blue")


@st.cache_data(max_entries=8, show_spinner="Calculating portfolio risk ...")
def cached_results(prices: pd.DataFrame, weights: dict[str, float]) -> LiveResults:
    """The prices themselves are part of the cache key: new data can never show old results."""
    return calculate(prices, weights)


@st.cache_data(max_entries=8, show_spinner="Backtesting this portfolio ...")
def cached_backtest(prices: pd.DataFrame, weights: dict[str, float]) -> BacktestAnalysis:
    return backtest_portfolio(cached_results(prices, weights))


# --- Building the portfolio ---
# state.assets      tickers being edited in the sidebar
# state.applied     the portfolio shown on the page: weights and checked data
# state.blocked     why the last portfolio was refused, if it was


def edit_percentages(percentages: dict[str, float]) -> None:
    state.assets = list(percentages)
    state.message = None
    for ticker, value in percentages.items():
        state[f"allocation_{ticker}"] = value


def reset_portfolio() -> None:
    edit_percentages({ticker: round(weight * 100, 4) for ticker, weight in config.WEIGHTS.items()})
    state.applied = None  # filled from the validated Stage 1b data
    state.blocked = None


def add_stock() -> None:
    try:
        ticker = ticker_to_add(state.search, state.assets)
    except ValueError as problem:
        state.message = str(problem)
        return
    state.assets = [*state.assets, ticker]
    state[f"allocation_{ticker}"] = 0.0
    state.search = None
    state.message = None


def remove_stock(ticker: str) -> None:
    state.assets = [other for other in state.assets if other != ticker]
    state.message = None


def apply_portfolio(weights: dict[str, float], verified: pd.DataFrame, reviewed: frozenset = frozenset()) -> None:
    """Check the data, then switch to the new portfolio. If the data is refused, keep the old one."""
    state.message = None
    try:
        with st.spinner("Downloading and checking prices ..."):
            data = prepare_prices(list(weights), verified, reviewed)
    except DataBlocked as problem:
        state.blocked = {"weights": weights, "problems": problem.problems, "moves": problem.moves}
        return
    state.applied = {"weights": weights, "data": data}
    state.blocked = None


def sidebar(verified: pd.DataFrame) -> None:
    with st.sidebar:
        st.title("RiskLens")
        st.caption("Portfolio risk analytics for NSE stocks and ETFs")
        st.subheader("Add a stock or ETF")
        st.selectbox(
            "Search by symbol or name", list(symbol_list().index), index=None, key="search",
            format_func=describe_symbol, placeholder="For example INFY or Infosys",
        )
        st.button("Add stock", on_click=add_stock, width="stretch", key="add", icon=":material/add:")
        if state.message:
            st.warning(state.message)

        st.subheader("Allocation (% of portfolio)")
        names = display_names(state.assets)
        compact = sidebar_labels(state.assets)
        for ticker in state.assets:
            left, right = st.columns([3, 2], vertical_alignment="bottom")
            left.number_input(compact[ticker], min_value=0.0, max_value=100.0, step=5.0, format="%.2f",
                              key=f"allocation_{ticker}")
            right.button("Remove", key=f"remove_{ticker}", on_click=remove_stock, args=(ticker,),
                         width="stretch")
        entered = {ticker: state[f"allocation_{ticker}"] for ticker in state.assets}
        st.markdown(f"**Total: {allocation_total(entered):.2f}%**")
        problem = allocation_problem(entered, names)
        if problem:
            st.warning(problem)
        applied = state.applied["weights"]
        if not problem and not same_allocation(to_weights(entered), applied):
            st.info("Not applied yet. Select Apply portfolio.")

        if st.button("Apply portfolio", type="primary", width="stretch", key="apply", disabled=problem is not None):
            apply_portfolio(to_weights(entered), verified)
            st.rerun()
        if state.assets:
            st.button("Equal weights", width="stretch", key="equal",
                      on_click=lambda: edit_percentages(equal_percentages(state.assets)))
        st.button("Reset to original portfolio", width="stretch", on_click=reset_portfolio, key="reset")
        if st.button("Refresh market data", width="stretch", key="refresh_data", icon=":material/refresh:"):
            from run_stage1 import refresh_stage1

            try:
                with st.spinner("Downloading latest real prices and verifying with NSE ..."):
                    refresh_stage1(refresh=True)
            except (ValueError, OSError) as problem:
                state.data_error = f"Refresh failed (kept previous validated data): {problem}"
            else:
                st.cache_data.clear()
                state.version = None
                state.data_error = None
                state.backtested = None
                st.rerun()
        st.caption("Educational project. Not investment advice.")


def blocked_message(verified: pd.DataFrame) -> None:
    """Explain why a portfolio was refused, and let the user review genuine large moves."""
    blocked = state.blocked
    names = display_names(list(blocked["weights"]))
    with st.container(border=True):
        st.error(f"This portfolio was not applied: {describe_allocation(blocked['weights'], names)}. "
                 "The page still shows the previous portfolio.", icon=":material/block:")
        if blocked["problems"]:
            bullets(blocked["problems"])
        moves = blocked["moves"]
        if moves is None:
            return
        st.markdown(f"**Price moves above {config.LARGE_MOVE_LIMIT:.0%} in one day.** They match NSE's official closes, but "
                    "a match does not show the cause. After a **demerger**, the price drops although holders also "
                    "receive shares in the new company. Such a drop is not a loss and would distort every risk figure.")
        table(pd.DataFrame({
            "Asset": moves["asset"], "Date": [f"{d:%d %b %Y}" for d in moves["date"]],
            "One-day move": [f"{v:+.1%}" for v in moves["one_day_move"]],
        }))
        if blocked["problems"]:
            return
        sure = st.checkbox("I checked these dates. They are real gains or losses, not demergers or similar events.",
                           key="reviewed")
        if st.button("Use this portfolio", key="accept", disabled=not sure):
            reviewed = frozenset((m.asset, f"{m.date:%Y-%m-%d}") for m in moves.itertuples())
            apply_portfolio(blocked["weights"], verified, reviewed)
            st.rerun()


# --- Pages ---


def overview(results: LiveResults) -> None:
    named = portfolio_report.with_names(results.portfolio, results.names)
    past = named.performance.loc["Portfolio"]
    window, level = results.risk.windows[0], results.risk.confidence_levels[0]
    estimate = results.next_day("Historical", window, level)
    dates = results.portfolio.returns.index
    quiet = {"delta_color": "off", "delta_arrow": "off", "border": True}

    st.subheader("Past performance")
    history_label(f"Returns analysed: {dates[0]:%d %b %Y} to {dates[-1]:%d %b %Y} (from prior-day close)")
    cards = st.columns(4)
    cards[0].metric("Annualised return", f"{past['annualised_return']:.1%}", border=True)
    cards[1].metric("Annualised volatility", f"{past['annualised_volatility']:.1%}", border=True)
    cards[2].metric("Maximum drawdown", f"{past['max_drawdown']:.1%}", border=True)
    top = named.risk["share_of_risk"].idxmax()
    cards[3].metric("Largest source of risk", f"{named.risk.loc[top, 'share_of_risk']:.0%}", delta=top, **quiet)

    st.subheader("Next-day risk")
    estimate_label(f"Model estimate for the first trading day after {dates[-1]:%d %b %Y}")
    scenarios = results.scenarios["Portfolio"]
    cards = st.columns(3)
    cards[0].metric(f"{level:.0%} Value at Risk", f"{estimate['var']:.2%}", delta=rupees(estimate["var_inr"]), **quiet,
                    help="The loss this model expects to be exceeded on 1% of days. It is not the largest possible loss.")
    cards[1].metric(f"{level:.0%} Expected Shortfall", f"{estimate['es']:.2%}", delta=rupees(estimate["es_inr"]), **quiet,
                    help="The average loss on days at least as bad as VaR.")
    cards[2].metric("Worst hypothetical scenario", f"{scenarios.min():.1%}", delta=scenarios.idxmin(), **quiet,
                    help="An invented shock. It has no probability attached.")
    st.caption(f"Historical Simulation, {window}-day window, hypothetical {rupees(results.portfolio_value)} portfolio.")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Growth of 100 invested")
        show(charts.growth_chart(named.wealth[["Portfolio"]]).update_layout(showlegend=False, height=380), "overview_growth")
    with right:
        st.subheader("Money and risk")
        show(charts.risk_chart(named.risk).update_layout(height=380), "overview_risk")


def performance(results: LiveResults, prices: pd.DataFrame) -> None:
    named = portfolio_report.with_names(results.portfolio, results.names)
    history_label()
    st.caption("Past results of the chosen weights, restored at every close, without costs.")
    st.subheader("Growth of 100 invested")
    show(charts.growth_chart(named.wealth), "growth")
    st.subheader("Portfolio drawdown")
    st.caption("Distance below the highest value reached up to that day.")
    show(charts.drawdown_chart(named.wealth["Portfolio"]), "drawdown")
    st.subheader("Performance summary")
    table(portfolio_report.performance_table(named.performance))

    st.subheader("Risk-adjusted performance")
    rf_pct = st.number_input(
        "Assumed annualised risk-free rate (%, editable INR T-bill assumption — not a live feed)",
        min_value=0.0, max_value=20.0, value=config.DEFAULT_RISK_FREE_RATE * 100, step=0.25, format="%.2f",
        key="rf_rate",
    )
    ratios = analytics.risk_adjusted_metrics(
        results.portfolio.returns["Portfolio"], results.portfolio.wealth["Portfolio"],
        config.TRADING_DAYS_PER_YEAR, risk_free_rate=rf_pct / 100.0,
    )
    cards = st.columns(3)
    cards[0].metric("Sharpe ratio", "-" if pd.isna(ratios["sharpe"]) else f"{ratios['sharpe']:.2f}", border=True,
                    help="Annualised arithmetic excess return divided by annualised volatility.")
    cards[1].metric("Sortino ratio", "-" if pd.isna(ratios["sortino"]) else f"{ratios['sortino']:.2f}", border=True,
                    help="Annualised arithmetic excess return divided by target downside deviation below rf.")
    cards[2].metric("Calmar ratio", "-" if pd.isna(ratios["calmar"]) else f"{ratios['calmar']:.2f}", border=True,
                    help="Annualised geometric return divided by absolute maximum drawdown.")
    st.caption(f"Daily excess returns use rf = {rf_pct:.2f}% annualised (compounded to a daily rate). Historical only.")

    with st.expander("Daily rebalancing vs. buy and hold (with trading-cost sensitivity)"):
        cost_bps = st.slider("One-way transaction cost on rebalancing turnover (bps)", 0, 50, 0, step=5, key="cost_bps")
        bh_wealth, bh_summary = analytics.buy_and_hold_comparison(
            prices, results.weights, config.TRADING_DAYS_PER_YEAR, cost_bps=float(cost_bps)
        )
        show(charts.growth_chart(bh_wealth).update_layout(height=340), "rebal_vs_bh")
        table(pd.DataFrame({
            "Strategy": bh_summary["Strategy"],
            "Total return": [f"{v:.1%}" for v in bh_summary["Total return"]],
            "Annualised return": [f"{v:.1%}" for v in bh_summary["Annualised return"]],
            "Annualised volatility": [f"{v:.1%}" for v in bh_summary["Annualised volatility"]],
            "Max drawdown": [f"{v:.1%}" for v in bh_summary["Max drawdown"]],
            "Annual turnover (one-way)": [f"{v:.0%}" for v in bh_summary["Annual turnover (one-way)"]],
        }))

    left, right = st.columns(2)
    with left:
        st.subheader("Correlation of daily returns")
        show(charts.correlation_chart(named.correlation), "correlation")
    with right:
        st.subheader("Share of money and share of risk")
        show(charts.risk_chart(named.risk), "risk_share")
    st.subheader("Risk contributions")
    table(portfolio_report.risk_table(named.risk))


def value_at_risk(results: LiveResults) -> None:
    risk, last = results.risk, results.portfolio.returns.index[-1]
    window = st.segmented_control(
        "Estimation window", risk.windows, default=risk.windows[0], required=True, key="window",
        format_func=lambda days: f"{days} days",
    )
    st.subheader("Next-day estimates")
    estimate_label(f"Model estimate for the first trading day after {last:%d %b %Y}")
    for level in risk.confidence_levels:
        st.markdown(f"**{level:.0%} confidence**")
        for column, model in zip(st.columns(len(risk_charts.MODEL_COLOURS)), risk_charts.MODEL_COLOURS):
            row = results.next_day(model, window, level)
            column.metric(f"{model} VaR", f"{row['var']:.2%}", border=True, delta_color="off", delta_arrow="off",
                          delta=f"{rupees(row['var_inr'])}  |  ES {row['es']:.2%}")
    show(risk_charts.latest_chart(risk.latest, window), "latest")
    bullets([
        "**Historical** uses past returns as they are.",
        "**Normal** assumes a normal distribution and weighs every day in the window equally.",
        "**EWMA** also assumes a normal distribution, but recent days weigh more. The window changes only its "
        "starting value.",
        "**FHS** (Filtered Historical Simulation) combines causal EWMA volatility scaling with empirical past shocks "
        "(no normality assumption).",
    ])
    st.info(f"VaR is not the largest possible loss. {NOT_BACKTESTED}", icon=":material/info:")

    st.subheader("Expected Shortfall")
    st.caption("The average loss on days at least as bad as VaR. Historical and FHS ES average empirical bad days; "
               "Normal and EWMA ES come from a formula.")
    estimates = risk_report.latest_table(risk)
    table(estimates[estimates["Window"] == f"{window} days"])
    st.markdown("**How uncertain is the Historical estimate?**")
    st.caption("Both 252d and 500d windows. Middle 90% of 5,000 random resamples; true uncertainty is probably larger.")
    table(risk_report.compact_uncertainty_table(risk.uncertainty))

    st.subheader("How the estimates changed over time")
    history_label("Past one-day-ahead estimates: each uses returns up to the day before")
    measure = st.segmented_control("Measure", ["var", "es"], default="var", required=True, key="measure",
                                   format_func={"var": "VaR", "es": "Expected Shortfall"}.get)
    show(risk_charts.rolling_chart(risk.rolling, measure, window), "rolling")

    st.subheader("Are returns normal?")
    dist_level = st.segmented_control("Confidence level for distribution view", risk.confidence_levels,
                                      default=risk.confidence_levels[0], required=True, key="dist_level",
                                      format_func=lambda v: f"{v:.0%}")
    show(risk_charts.distribution_chart(risk.returns, risk.latest, window, dist_level), "distribution")
    st.caption("A normal distribution has skewness 0 and excess kurtosis 0. Fat tails cause Normal and EWMA to "
               "understate extreme 99% losses.")
    table(risk_report.shape_table(risk.shape))

    st.subheader("252-day vs. 500-day estimation windows")
    st.caption(f"{dist_level:.0%} VaR compared on dates where both windows have a forecast.")
    left, right = st.columns(2)
    with left:
        st.markdown("**Historical VaR**")
        show(risk_charts.window_chart(risk.rolling, "Historical", dist_level), "win_hist")
    with right:
        st.markdown("**Normal VaR**")
        show(risk_charts.window_chart(risk.rolling, "Normal", dist_level), "win_norm")


def stress_tests(results: LiveResults) -> None:
    past, assumed, volatile = st.tabs(["Past crises", "Hypothetical scenarios", "Normal and volatile days"])
    with past:
        history_label("Historical analysis: past crises with the chosen weights")
        left_out = set(config.CRISIS_PERIODS) - set(results.crises["crisis"])
        if left_out:
            st.warning(f"Not covered, because not every asset had prices yet: {', '.join(sorted(left_out))}.")
        totals = results.crises.set_index("crisis")["portfolio_return"]
        show(stage4_charts.contribution_chart(results.crisis_contributions.rename(columns=results.names), totals), "crises")
        table(crisis_table(results))
        names = list(results.crises["crisis"])
        if state.get("crisis") not in names:
            state.crisis = totals.idxmin()
        chosen = st.selectbox("Follow one crisis day by day", names, key="crisis")
        row = results.crises.set_index("crisis").loc[chosen]
        st.caption(f"{row['what_happened']}. Value of 100 at the last close before the fall.")
        show(stage4_charts.crisis_path_chart(
            results.portfolio.returns.rename(columns=results.names), row["start"], row["end"]), "crisis_path")
    with assumed:
        st.badge("Hypothetical: invented shocks with no probability", icon=":material/science:", color="orange")
        show(stage4_charts.contribution_chart(
            results.scenarios.drop(columns="Portfolio").rename(columns=results.names),
            results.scenarios["Portfolio"]), "scenarios")
        table(stress_report.scenario_table(results))
        st.markdown("**Assumed price changes**")
        if set(results.weights) != set(config.TICKERS):
            kinds = ", ".join(f"{results.names[t]}: {kind.lower()}" for t, kind in results.classes.items())
            st.caption(f"General shocks by asset class, from the NSE list. {kinds}.")
        table(stress_report.assumption_table(results))
    with volatile:
        history_label()
        st.caption(f"A day is volatile if the {config.VOLATILITY_DAYS} days before it were unusually volatile. The "
                   "threshold uses the whole period, so it describes the past and is not a warning signal.")
        show(stage4_charts.volatility_chart(results.portfolio.returns["Portfolio"], results.volatile,
                                            results.threshold, config.VOLATILITY_DAYS), "volatility")
        table(stress_report.regime_table(results.regimes))
        for column, regime in zip(st.columns(2), ["Normal", "Volatile"]):
            with column:
                st.markdown(f"**Correlation on {regime.lower()} days**")
                named = results.correlations[regime].rename(index=results.names, columns=results.names)
                show(charts.correlation_chart(named), f"correlation_{regime}")
        st.subheader("VaR exceptions on normal and volatile days")
        st.caption(f"All {config.VAR_WINDOWS[0]}-day forecasts, including dates before the common backtest period. "
                   "Volatile-day samples are small, so interpret rates carefully.")
        aligned = backtesting.align_losses(results.portfolio.returns["Portfolio"], results.risk.rolling)
        table(stress_report.regime_exceptions_table(
            stress.exceptions_by_regime(aligned, results.volatile, config.VAR_WINDOWS[0])
        ))


def show_backtest(analysis: BacktestAnalysis, key: str) -> None:
    results = analysis.results
    st.caption(f"{results['days'].iloc[0]} one-day forecasts, {results['first_date'].iloc[0]:%d %b %Y} to "
               f"{results['last_date'].iloc[0]:%d %b %Y}. Each forecast uses returns up to the previous trading day.")
    bullets(backtest_report.findings(analysis))
    show(stage4_charts.rates_chart(results, analysis.power), f"rates_{key}")
    st.caption("Dashed line: promised rate. Green band: rates the Kupiec test does not reject. "
               "'Not rejected' is not proof that a model is accurate.")

    st.subheader("Actual losses and VaR forecasts")
    left, right = st.columns(2)
    level = left.segmented_control("Confidence", config.CONFIDENCE_LEVELS, default=config.CONFIDENCE_LEVELS[0],
                                   required=True, key=f"level_{key}", format_func=lambda v: f"{v:.0%}")
    window = right.segmented_control("Window", config.VAR_WINDOWS, default=config.VAR_WINDOWS[0], required=True,
                                     key=f"window_{key}", format_func=lambda v: f"{v} days")
    show(stage4_charts.exceptions_chart(common_dates(analysis.aligned), window, level), f"exceptions_{key}")

    st.subheader("Test results")
    basel = backtest_report.basel_table(analysis)
    if not basel.empty:
        st.markdown("**Basel traffic light (latest 250 days, 99% VaR)**")
        st.caption("Regulatory zones: Green (0–4 exceptions, 3.00x multiplier), Yellow (5–9, 3.40x–3.85x), "
                   "Red (10+, 4.00x). Uses the most recent 250 trading days, unlike the full-period Kupiec test below.")
        table(basel)
    st.markdown("**Exception rate: Kupiec test and exact binomial test**")
    st.caption("For small samples (e.g. 250 days at 99%), the chi-square approximation can reject 0 exceptions even "
               "though P(X=0) = 8.1%; Binom p avoids that approximation.")
    table(backtest_report.compact_coverage_table(analysis))
    es_summary = backtest_report.es_table(analysis)
    if not es_summary.empty:
        st.markdown("**Expected Shortfall backtest (Acerbi–Szekely Z1 & Z2)**")
        st.caption("Positive-loss convention: 0 = calibrated, negative = risk understated. "
                   "Z1 measures loss severity given an exception; Z2 tests count and severity jointly. "
                   "Ref 5% is the 5th-percentile Z2 value under i.i.d. normal returns (reference benchmark only).")
        table(es_summary)
    st.markdown("**Clustering: Christoffersen tests (simulated p-values)**")
    st.caption("Pairs = back-to-back exceptions. Simulated p-values avoid small-sample chi-square distortion.")
    table(backtest_report.compact_clustering_table(analysis))
    with st.expander("Compare textbook chi-square vs. simulated p-values"):
        table(backtest_report.clustering_comparison_table(analysis))
    with st.expander("What the tests cannot tell you"):
        table(backtest_report.power_table(analysis.power))
        bullets(backtest_report.limits(analysis))


def backtest(results: LiveResults, prices: pd.DataFrame, is_original: bool) -> None:
    this, original = "This portfolio", "Original portfolio (saved baseline)"
    choice = st.segmented_control("Which portfolio?", [this, original], default=this, required=True, key="which_backtest")
    if choice == this:
        st.badge(f"NEW BACKTEST: {describe_allocation(results.weights, results.names)}",
                 icon=":material/science:", color="blue")
        st.warning("The VaR forecasts never use later returns, but you chose this portfolio knowing the past. If you "
                   "change it until a model is no longer rejected, the test loses its meaning.")
        if st.button("Run backtest for this portfolio", type="primary", key="run_backtest"):
            state.backtested = results.weights
        if state.get("backtested") == results.weights:
            show_backtest(cached_backtest(prices, results.weights), "this")
        return
    try:
        saved = load_baseline(config.STAGE4_FOLDER)
    except (ValueError, OSError) as problem:
        st.warning(f"The saved baseline cannot be shown. {problem}")
        return
    st.badge(f"BASELINE: {describe_allocation(saved.weights.to_dict(), config.TICKERS)}",
             icon=":material/bookmark:", color="violet")
    if is_original:
        st.info("These saved Stage 4 results belong to the original portfolio, which is the one applied now.")
    else:
        st.error("These results do NOT apply to your current portfolio. They were calculated for the original "
                 "portfolio and are no evidence for or against yours.", icon=":material/block:")
    show_backtest(saved, "baseline")


def method_and_reports(results: LiveResults, data, prices: pd.DataFrame, is_original: bool) -> None:
    portfolio = describe_allocation(results.weights, results.names)
    st.subheader("Download reports")
    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown("**This portfolio**")
        st.caption(portfolio)
        download = {"width": "stretch", "on_click": "ignore", "icon": ":material/download:"}
        st.download_button("Risk report (HTML)", lambda: build_report(results, data), "risklens_risk_report.html",
                           "text/html", key="download_report", **download)
        st.download_button("Backtest report (HTML)",
                           lambda: backtest_report.build_html(cached_backtest(prices, results.weights), portfolio),
                           "risklens_backtest_report.html", "text/html", key="download_own_backtest", **download)
        st.download_button("Main figures (CSV)", build_csv(results), "risklens_figures.csv", "text/csv",
                           key="download_csv", **download)
        st.download_button(
            "Full analytics bundle (ZIP)",
            lambda: build_bundle_zip(results, cached_backtest(prices, results.weights)),
            "risklens_analytics_bundle.zip", "application/zip", key="download_bundle", **download,
        )
    with right.container(border=True):
        st.markdown("**Original portfolio only (saved baseline)**")
        try:
            saved = load_baseline(config.STAGE4_FOLDER)
            page = (config.STAGE4_FOLDER / "backtest_report.html").read_bytes()
        except (ValueError, OSError) as problem:
            st.warning(f"The saved baseline is not available. {problem}")
        else:
            st.caption(describe_allocation(saved.weights.to_dict(), config.TICKERS))
            st.download_button("Baseline backtest report (HTML)", page, "risklens_baseline_backtest.html", "text/html",
                               key="download_baseline", **download)
            if not is_original:
                st.caption("This report does not apply to your current portfolio.")

    st.subheader("Data quality")
    bullets(data_notes(data))
    table(data.summary)
    if not data.log.empty:
        with st.expander(f"Every change made to newly added assets ({len(data.log)})"):
            shown = data.log.assign(date=[f"{d:%d %b %Y}" for d in data.log["date"]])
            table(shown.rename(columns=lambda name: name.replace("_", " ").capitalize()))
    st.subheader("Assumptions")
    bullets(assumptions(results))
    st.subheader("Models")
    bullets(risk_report.model_conventions(results.risk))
    st.subheader("Limitations")
    bullets([*limitations(results), *risk_report.core_weaknesses(results.risk)])


# --- The page itself ---


def main() -> None:
    try:
        version = stage1_inputs()
        verified = load_clean_prices(config.CLEAN_FILE, version)
    except (ValueError, OSError) as problem:
        st.title("RiskLens")
        st.error(f"Validated data is not available. {problem}")
        st.code("python run_stage1.py\npython run_stage4.py", language="powershell")
        return

    if state.get("version") != version:  # first visit, or Stage 1 was run again with other settings
        state.version = version
        reset_portfolio()
    if state.applied is None:
        state.applied = {"weights": dict(config.WEIGHTS), "data": prepare_prices(list(config.WEIGHTS), verified)}

    sidebar(verified)
    weights, data = state.applied["weights"], state.applied["data"]
    is_original = same_allocation(weights, config.WEIGHTS)
    st.title("Portfolio risk dashboard")
    if state.get("data_error"):
        st.error(state.data_error)
    if state.blocked:
        blocked_message(verified)
    last_date = data.prices.index[-1]
    behind = weekdays_behind(last_date)
    if behind <= 1:
        st.badge(f"Data through {last_date:%d %b %Y} (up to date)", icon=":material/check_circle:", color="green")
    else:
        st.badge(f"Data through {last_date:%d %b %Y} ({behind} weekdays behind — click Refresh market data)",
                 icon=":material/schedule:", color="orange")
    st.markdown(f"**{'Original' if is_original else 'Custom'} portfolio:** "
                f"{describe_allocation(weights, display_names(list(weights)))}. "
                f"Data from {data.prices.index[0]:%d %b %Y} to {last_date:%d %b %Y}.")
    if data.warnings:
        st.warning(" ".join(data.warnings))

    page = st.segmented_control("Page", PAGES, default=PAGES[0], required=True, key="page",
                                label_visibility="collapsed", width="stretch")
    try:
        results = cached_results(data.prices, weights)
    except ValueError as problem:
        st.error(f"The risk figures could not be calculated. {problem}")
        return
    if page == "Overview":
        overview(results)
    elif page == "Performance":
        performance(results, data.prices)
    elif page == "VaR and ES":
        value_at_risk(results)
    elif page == "Stress tests":
        stress_tests(results)
    elif page == "Backtest":
        backtest(results, data.prices, is_original)
    else:
        method_and_reports(results, data, data.prices, is_original)


main()
