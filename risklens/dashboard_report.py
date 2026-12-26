"""Tables and the downloadable report for the allocation applied in the dashboard."""

import io
import zipfile

import pandas as pd

from risklens import backtesting, charts, portfolio_report, risk_charts, risk_report, stage4_charts, stress_report
from risklens.backtest_report import BacktestAnalysis
from risklens.custom_data import PreparedData
from risklens.dashboard import LiveResults, describe_allocation
from risklens.html_page import html_figures, html_list, html_page, html_table, html_tiles
from risklens.risk_report import rupees

NOT_BACKTESTED = (
    "These estimates are not evidence of their own reliability. See the separate backtest of this same portfolio. A "
    "backtest of any other portfolio, including the original one, says nothing about this one."
)


def crisis_table(results: LiveResults) -> pd.DataFrame:
    """Past crises. VaR is not shown beside the losses, because that would look like a backtest."""
    data = results.crises
    return pd.DataFrame({
        "Crisis": data["crisis"],
        "Period": [f"{s:%d %b %Y} to {e:%d %b %Y}" for s, e in zip(data["start"], data["end"])],
        "Trading days": data["trading_days"].astype(str),
        "Portfolio result": [f"{v:.1%}" for v in data["portfolio_return"]],
        "In rupees": [rupees(v * results.portfolio_value) for v in data["portfolio_return"]],
        "Worst day": [f"{v:.1%} ({d:%d %b %Y})" for v, d in zip(data["worst_day_return"], data["worst_day"])],
    })


def data_notes(data: PreparedData | None) -> list[str]:
    """How the prices were checked. None means the original assets from Stage 1b."""
    if data is None or (data.summary["Data check"] != "Automatic checks").all():
        return ["Every price was compared with official NSE closes in Stage 1b."]
    return [
        "Newly added assets passed automatic checks only: calendar, missing prices, large moves and known problem "
        "dates were compared with official NSE closes. Small Yahoo errors on other dates may remain.",
        "Demergers and rights issues that move a price by less than 20% are not detected. Check such stocks yourself.",
        *data.warnings,
    ]


def limitations(results: LiveResults) -> list[str]:
    """Only the limitations that apply to this portfolio."""
    general = list(portfolio_report.GENERAL_LIMITATIONS)
    if "RELIANCE.NS" in results.weights:
        general.append(portfolio_report.RELIANCE_DEMERGER_NOTE)
    return [NOT_BACKTESTED, *general, *stress_report.SCENARIO_AND_CRISIS_LIMITATIONS,
            "VaR is not the largest possible loss, and 99% estimates rest on very few extreme days."]


def assumptions(results: LiveResults) -> list[str]:
    """The points a reader must know before using any number."""
    general = portfolio_report.core_assumptions(
        portfolio_report.with_names(results.portfolio, results.names),
        source_note="Source: Yahoo Finance adjusted closes, checked against official NSE closes.",
    )
    return [
        *general,
        "VaR and Expected Shortfall are positive numbers for a loss. Returns and drawdowns keep their own sign.",
        "Historical results show how today's chosen weights would have performed. Nobody held this portfolio.",
        "Next-day estimates use only returns up to the last date in the data. They are model estimates, not predictions.",
        "Hypothetical scenarios are invented round numbers with no probability attached.",
        f"Rupee figures assume a hypothetical {rupees(results.portfolio_value)} portfolio.",
    ]


def build_report(results: LiveResults, data: PreparedData | None = None) -> str:
    """One self-contained HTML report for the applied allocation."""
    named = portfolio_report.with_names(results.portfolio, results.names)
    history = named.performance.loc["Portfolio"]
    window, level = results.risk.windows[0], results.risk.confidence_levels[0]
    estimate = results.next_day("Historical", window, level)
    contributions = results.crisis_contributions.rename(columns=results.names)
    scenarios = results.scenarios.drop(columns="Portfolio").rename(columns=results.names)
    last = results.portfolio.returns.index[-1]
    tiles = [
        ("Annualised return (past)", f"{history['annualised_return']:.1%}"),
        ("Annualised volatility (past)", f"{history['annualised_volatility']:.1%}"),
        ("Maximum drawdown (past)", f"{history['max_drawdown']:.1%}"),
        (f"Next-day {level:.0%} VaR (estimate)", f"{estimate['var']:.2%} ({rupees(estimate['var_inr'])})"),
        (f"Next-day {level:.0%} ES (estimate)", f"{estimate['es']:.2%} ({rupees(estimate['es_inr'])})"),
    ]
    figures = [
        ("Past performance", "Value of 100 invested, dividends reinvested, no costs.", charts.growth_chart(named.wealth)),
        ("Past drawdown", "Distance below the highest value reached so far.",
         charts.drawdown_chart(named.wealth["Portfolio"])),
        ("Share of money and share of risk", "Based on the whole period.", charts.risk_chart(named.risk)),
        ("Next-day VaR and Expected Shortfall", f"Model estimates, {window}-day window.",
         risk_charts.latest_chart(results.risk.latest, window)),
        ("Past crises", "Contribution of each asset with the chosen weights.",
         stage4_charts.contribution_chart(contributions, results.crises.set_index("crisis")["portfolio_return"])),
        ("Hypothetical scenarios", "Invented shocks. No probability is attached.",
         stage4_charts.contribution_chart(scenarios, results.scenarios["Portfolio"])),
    ]
    quality = "" if data is None else html_table(data.summary)
    body = f"""<p>Allocation: {describe_allocation(results.weights, results.names).replace("&", "&amp;")}. Data up to
{last:%d %b %Y}. Educational project, not investment advice.</p>
{html_tiles(tiles)}
<section><h2>Important</h2>{html_list([NOT_BACKTESTED])}</section>
<section><h2>Data quality</h2>{quality}{html_list(data_notes(data))}</section>
<section><h2>Past performance</h2>{html_table(portfolio_report.performance_table(named.performance))}</section>
<section><h2>Risk contributions</h2>{html_table(portfolio_report.risk_table(named.risk))}</section>
<section><h2>Next-day risk estimates</h2>{html_table(risk_report.latest_table(results.risk))}</section>
<section><h2>Uncertainty of the Historical estimate</h2>
{html_table(risk_report.uncertainty_table(results.risk.uncertainty))}</section>
<section><h2>Past crises</h2>{html_table(crisis_table(results))}</section>
<section><h2>Hypothetical scenarios: assumptions</h2>{html_table(stress_report.assumption_table(results))}</section>
<section><h2>Hypothetical scenarios: results</h2>{html_table(stress_report.scenario_table(results))}</section>
{html_figures(figures)}
<section><h2>Assumptions</h2>{html_list(assumptions(results))}</section>
<section><h2>Limitations</h2>{html_list(limitations(results))}</section>"""
    return html_page("RiskLens risk report", body)


def build_csv(results: LiveResults) -> str:
    """The main figures as one simple table: section, item, measure, value."""
    rows = [("allocation", results.names[t], "weight", w) for t, w in results.weights.items()]
    performance = results.portfolio.performance.rename(index=results.names)
    for name, row in performance.iterrows():
        for measure in ("total_return", "annualised_return", "annualised_volatility", "max_drawdown"):
            rows.append(("past performance", name, measure, row[measure]))
    for row in results.risk.latest.itertuples():
        item = f"{row.model} {row.confidence:.0%} {row.window} days"
        rows += [("next-day estimate", item, "VaR", row.var), ("next-day estimate", item, "Expected Shortfall", row.es)]
    for row in results.crises.itertuples():
        rows.append(("past crisis", row.crisis, "portfolio return", row.portfolio_return))
    for name, value in results.scenarios["Portfolio"].items():
        rows.append(("hypothetical scenario", name, "portfolio return", value))
    return pd.DataFrame(rows, columns=["section", "item", "measure", "value"]).to_csv(index=False)


def build_bundle_zip(results: LiveResults, backtest_analysis: BacktestAnalysis | None = None) -> bytes:
    """Export all analytics tables for the actively applied portfolio as a ZIP of CSVs."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("summary_figures.csv", build_csv(results))
        archive.writestr("daily_returns.csv", results.portfolio.returns.rename_axis("Date").to_csv())
        archive.writestr("performance.csv", results.portfolio.performance.rename_axis("asset").to_csv())
        archive.writestr("correlation.csv", results.portfolio.correlation.to_csv())
        archive.writestr("covariance_annualised.csv", results.portfolio.covariance.to_csv())
        archive.writestr("risk_contributions.csv", results.portfolio.risk.rename_axis("asset").to_csv())
        archive.writestr("latest_risk.csv", results.risk.latest.to_csv(index=False))
        archive.writestr("rolling_risk.csv", results.risk.rolling.to_csv(index=False, date_format="%Y-%m-%d"))
        archive.writestr("crisis_results.csv", results.crises.to_csv(index=False, date_format="%Y-%m-%d"))
        archive.writestr("crisis_contributions.csv", results.crisis_contributions.to_csv())
        archive.writestr("hypothetical_results.csv", results.scenarios.to_csv())
        if backtest_analysis is not None:
            archive.writestr("backtest_results.csv", backtest_analysis.results.to_csv(index=False, date_format="%Y-%m-%d"))
            basel = backtesting.basel_traffic_light(backtest_analysis.aligned, backtest_analysis.window)
            if not basel.empty:
                archive.writestr("basel_traffic_light.csv", basel.to_csv(index=False, date_format="%Y-%m-%d"))
            es_bt = backtesting.es_backtest(backtest_analysis.aligned)
            if not es_bt.empty:
                archive.writestr("es_backtest.csv", es_bt.to_csv(index=False))
    return buffer.getvalue()
