"""The stress-testing report."""

from dataclasses import dataclass

import pandas as pd

from risklens import stage4_charts as charts
from risklens.charts import correlation_chart
from risklens.html_page import html_figures, html_list, html_page, html_table, html_tiles
from risklens.report import to_markdown
from risklens.risk_models import MODELS
from risklens.risk_report import rupees


@dataclass
class StressAnalysis:
    crises: pd.DataFrame
    crisis_contributions: pd.DataFrame
    scenarios: pd.DataFrame  # contributions, plus a Portfolio column
    shocks: dict[str, dict[str, float]]
    regimes: pd.DataFrame
    correlations: dict[str, pd.DataFrame]
    regime_exceptions: pd.DataFrame
    returns: pd.DataFrame  # Portfolio and one column per asset
    volatile: pd.Series
    threshold: float
    volatility_days: int
    latest_var: float  # headline Historical VaR for the next day
    confidence: float
    window: int
    portfolio_value: float
    names: dict[str, str]


def money(share: float, value: float) -> str:
    return rupees(share * value)


def crisis_table(analysis: StressAnalysis) -> pd.DataFrame:
    data = analysis.crises
    return pd.DataFrame({
        "Crisis": data["crisis"],
        "Period": [f"{s:%d %b %Y} to {e:%d %b %Y}" for s, e in zip(data["start"], data["end"])],
        "Trading days": data["trading_days"].astype(str),
        "Portfolio result": [f"{v:.1%}" for v in data["portfolio_return"]],
        "In rupees": [money(v, analysis.portfolio_value) for v in data["portfolio_return"]],
        "Worst day": [f"{v:.1%} ({d:%d %b})" for v, d in zip(data["worst_day_return"], data["worst_day"])],
        f"{analysis.confidence:.0%} VaR for that day": [
            "no forecast yet" if pd.isna(v) else f"{v:.1%}" for v in data["var_forecast"]],
        "Loss / VaR": ["-" if pd.isna(v) else f"{v:.1f}x" for v in data["loss_to_var"]],
    })


def contribution_table(contributions: pd.DataFrame, names: dict[str, str], first: str) -> pd.DataFrame:
    """Contributions in percentage points of portfolio value, with their total."""
    table = contributions.drop(columns="Portfolio", errors="ignore").rename(columns=names)
    table["Portfolio"] = table.sum(axis=1)
    text = (table * 100).round(1).add(0.0).map(lambda v: f"{v:.1f}%")
    return text.rename_axis(first).reset_index()


def assumption_table(analysis: StressAnalysis) -> pd.DataFrame:
    """The assumed price change of every asset in every scenario."""
    table = pd.DataFrame(analysis.shocks).T.rename(columns=analysis.names).map(lambda v: f"{v:+.0%}" if v else "0%")
    return table.rename_axis("Scenario").reset_index()


def scenario_table(analysis: StressAnalysis) -> pd.DataFrame:
    total = analysis.scenarios["Portfolio"]
    biggest = analysis.scenarios.drop(columns="Portfolio").rename(columns=analysis.names)
    return pd.DataFrame({
        "Scenario": total.index,
        "Portfolio result": [f"{v:.1%}" for v in total],
        "In rupees": [money(v, analysis.portfolio_value) for v in total],
        "Multiple of next-day VaR": [f"{-v / analysis.latest_var:.1f}x" for v in total],
        "Largest loss comes from": [
            "several equally" if (row.round(10) == row.round(10).min()).sum() > 1 else row.idxmin()
            for _, row in biggest.iterrows()],
    })


def regime_table(regimes: pd.DataFrame) -> pd.DataFrame:
    rows = {
        "Days": [str(v) for v in regimes["days"]],
        "Share of all days": [f"{v:.1%}" for v in regimes["share_of_days"]],
        "Daily volatility": [f"{v:.2%}" for v in regimes["daily_volatility"]],
        "Average daily return": [f"{v:.2%}" for v in regimes["average_return"]],
        "Worst day": [f"{v:.1%}" for v in regimes["worst_day"]],
        "Best day": [f"{v:.1%}" for v in regimes["best_day"]],
        "Days losing more than 2%": [f"{v:.1%}" for v in regimes["share_of_days_losing_2_percent"]],
        "Average correlation between assets": [f"{v:.2f}" for v in regimes["average_correlation"]],
    }
    table = pd.DataFrame(rows).T
    table.columns = [f"{name} days" for name in regimes["regime"]]
    return table.rename_axis("Measure").reset_index()


def regime_exceptions_table(data: pd.DataFrame) -> pd.DataFrame:
    text = data.assign(shown=[f"{e} of {d} ({r:.1%})" for e, d, r in zip(data["exceptions"], data["days"], data["rate"])])
    wide = text.pivot(index=["confidence", "model"], columns="regime", values="shown").reset_index()
    wide["order"] = wide["model"].map({model: idx for idx, model in enumerate(MODELS)})
    wide = wide.sort_values(["confidence", "order"], ascending=[False, True])
    return pd.DataFrame({
        "Confidence": [f"{v:.0%}" for v in wide["confidence"]], "Model": wide["model"].to_numpy(),
        "Normal days": wide["Normal"].to_numpy(), "Volatile days": wide["Volatile"].to_numpy(),
    })


def findings(analysis: StressAnalysis) -> list[str]:
    crises, value = analysis.crises, analysis.portfolio_value
    worst = crises.loc[crises["portfolio_return"].idxmin()]
    parts = analysis.crisis_contributions.loc[worst["crisis"]].rename(analysis.names).sort_values()
    scenario = analysis.scenarios["Portfolio"].idxmin()
    loss = analysis.scenarios.loc[scenario, "Portfolio"]
    normal, volatile = (analysis.regimes.set_index("regime").loc[name] for name in ("Normal", "Volatile"))
    ratio = crises.dropna(subset="loss_to_var")
    top = ratio.loc[ratio["loss_to_var"].idxmax()] if not ratio.empty else None
    items = [
        f"The worst past crisis was the {worst['crisis']}: {worst['portfolio_return']:.1%}, or "
        f"{money(worst['portfolio_return'], value)}. The largest losses came from {parts.index[0]} "
        f"({parts.iloc[0]:.1%}) and {parts.index[1]} ({parts.iloc[1]:.1%}).",
        f"The worst hypothetical scenario is '{scenario}': {loss:.1%}, or {money(loss, value)}.",
        f"On volatile days, daily volatility was {volatile['daily_volatility'] / normal['daily_volatility']:.1f} times "
        f"that of normal days. The average correlation between assets was {volatile['average_correlation']:.2f} "
        f"instead of {normal['average_correlation']:.2f}, so diversification helped less when it was needed most.",
    ]
    if top is not None:
        items.append(f"Crisis losses can be far beyond VaR. On {top['worst_day']:%d %b %Y} the loss was "
                     f"{top['loss_to_var']:.1f} times the {analysis.confidence:.0%} VaR forecast for that day.")
    return items


def method(analysis: StressAnalysis) -> list[str]:
    days = analysis.volatility_days
    return [
        "Every test uses today's weights, not the weights an investor would have held at the time.",
        "Past crises: weights are restored at every close, as in Stage 2. The start date is the last close before the "
        "fall. Market crises run between closing levels of the Nifty 50, not of this portfolio.",
        "Contribution: portfolio value at the previous close x weight x asset return, added up over the crisis. "
        "Contributions sum exactly to the portfolio result.",
        "Hypothetical scenarios: all prices change at once. Contribution = weight x assumed change.",
        f"Volatile days: the volatility of the previous {days} days was more than one standard deviation above its "
        f"average (over {analysis.threshold:.2%} a day). The day's own return is never used to classify it.",
        f"Rupee figures assume a hypothetical {rupees(analysis.portfolio_value)} portfolio.",
    ]


SCENARIO_AND_CRISIS_LIMITATIONS = [
    "The hypothetical scenarios are invented round numbers. They are not forecasts and have no probability.",
    "Past crises are only the ones that happened. The next one may hit different assets.",
]
LIMITATIONS = [
    *SCENARIO_AND_CRISIS_LIMITATIONS,
    "The crises were selected because they were bad, so their worst days say nothing about how often VaR fails. "
    "The backtesting report measures that.",
    "The threshold for volatile days uses the whole period, so it could not have been known at the time.",
    "Correlations measured on volatile days are partly higher because large moves dominate them.",
    "Trading costs, liquidity, price limits and trading halts are ignored. In a real crisis, rebalancing at the "
    "closing price may be impossible.",
    "The assets were chosen with hindsight; companies that failed in a crisis are missing.",
]


def build_html(analysis: StressAnalysis) -> str:
    crises = analysis.crises
    named = analysis.returns.rename(columns=analysis.names)
    totals = crises.set_index("crisis")["portfolio_return"]
    worst = crises.loc[crises["portfolio_return"].idxmin()]
    scenario = analysis.scenarios["Portfolio"]
    regimes = analysis.regimes.set_index("regime")
    tiles = [
        ("Worst past crisis", f"{worst['portfolio_return']:.1%} ({worst['crisis']})"),
        ("Worst hypothetical scenario", f"{scenario.min():.1%} ({scenario.idxmin()})"),
        ("Volatility on volatile days",
         f"{regimes.loc['Volatile', 'daily_volatility'] / regimes.loc['Normal', 'daily_volatility']:.1f}x normal"),
        ("Average correlation", f"{regimes.loc['Normal', 'average_correlation']:.2f} to "
                                f"{regimes.loc['Volatile', 'average_correlation']:.2f}"),
    ]
    past = analysis.crisis_contributions.rename(columns=analysis.names)
    assumed = analysis.scenarios.drop(columns="Portfolio").rename(columns=analysis.names)
    correlations = {k: v.rename(index=analysis.names, columns=analysis.names) for k, v in analysis.correlations.items()}
    figures_past = [
        ("Past crises: contribution of each asset", "Bars to the right offset losses. The diamond is the total.",
         charts.contribution_chart(past, totals)),
        (f"{worst['crisis']}: day by day", "Value of 100 at the last close before the fall.",
         charts.crisis_path_chart(named, worst["start"], worst["end"])),
        ("Hypothetical scenarios: contribution of each asset", "Invented shocks. No probability is attached.",
         charts.contribution_chart(assumed, scenario)),
        ("When was the portfolio volatile?", f"Volatility of the {analysis.volatility_days} days before each day.",
         charts.volatility_chart(analysis.returns["Portfolio"], analysis.volatile, analysis.threshold,
                                 analysis.volatility_days)),
        ("Correlation on normal days", "Daily returns.", correlation_chart(correlations["Normal"])),
        ("Correlation on volatile days", "Same scale. Darker blue means moving together more.",
         correlation_chart(correlations["Volatile"])),
    ]
    dates = analysis.returns.index
    body = f"""<p>How much could the portfolio lose if something extreme happened? Hypothetical
{rupees(analysis.portfolio_value)} portfolio. Data from {dates[0]:%d %b %Y} to {dates[-1]:%d %b %Y}.</p>
{html_tiles(tiles)}
<section><h2>Findings</h2>{html_list(findings(analysis))}</section>
<section><h2>Past crises</h2>{html_table(crisis_table(analysis))}
{html_list([f"{row.crisis}: {row.what_happened}." for row in crises.itertuples()])}</section>
<section><h2>Past crises: contributions</h2><p>In percent of portfolio value at the start.</p>
{html_table(contribution_table(analysis.crisis_contributions, analysis.names, "Crisis"))}</section>
<section><h2>Hypothetical scenarios: assumed price changes</h2>{html_table(assumption_table(analysis))}</section>
<section><h2>Hypothetical scenarios: results</h2>
<p>The multiple compares each loss with the next-day {analysis.confidence:.0%} Historical VaR of
{analysis.latest_var:.2%}. It gives a sense of size only.</p>
{html_table(scenario_table(analysis))}
<p style="margin-top:16px">Contribution of each asset, in percent of portfolio value:</p>
{html_table(contribution_table(analysis.scenarios, analysis.names, "Scenario"))}</section>
<section><h2>Normal and volatile days</h2>{html_table(regime_table(analysis.regimes))}</section>
<section><h2>VaR exceptions on normal and volatile days</h2>
<p>All {analysis.window}-day forecasts, including those before the common comparison period of the backtest.
There are few volatile days, so read these rates with care.</p>
{html_table(regime_exceptions_table(analysis.regime_exceptions))}</section>
{html_figures(figures_past)}
<section><h2>Method</h2>{html_list(method(analysis))}</section>
<section><h2>Limitations</h2>{html_list(LIMITATIONS)}</section>"""
    return html_page("RiskLens stress-testing report", body)


def build_markdown(analysis: StressAnalysis) -> str:
    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) + "\n"

    return "\n".join([
        "# RiskLens stress-testing summary\n", "## Findings\n", bullets(findings(analysis)),
        "## Past crises\n", to_markdown(crisis_table(analysis)),
        "## Past crises: contributions\n",
        to_markdown(contribution_table(analysis.crisis_contributions, analysis.names, "Crisis")),
        "## Hypothetical scenarios: assumed price changes\n", to_markdown(assumption_table(analysis)),
        "## Hypothetical scenarios: results\n", to_markdown(scenario_table(analysis)),
        to_markdown(contribution_table(analysis.scenarios, analysis.names, "Scenario")),
        "## Normal and volatile days\n", to_markdown(regime_table(analysis.regimes)),
        "## VaR exceptions on normal and volatile days\n",
        to_markdown(regime_exceptions_table(analysis.regime_exceptions)),
        "## Method\n", bullets(method(analysis)), "## Limitations\n", bullets(LIMITATIONS),
    ])
