"""Save the Stage 2 results: CSV tables, a Markdown summary and an HTML report."""

from html import escape
from pathlib import Path

import pandas as pd

from risklens import charts
from risklens.analytics import PortfolioAnalysis
from risklens.html_page import html_figures, html_list, html_page, html_table, html_tiles
from risklens.report import to_markdown

OUTPUT_FILES = [
    "daily_returns.csv", "performance.csv", "covariance_annualised.csv", "correlation.csv",
    "risk_contributions.csv", "portfolio_summary.md", "portfolio_report.html",
]

GENERAL_LIMITATIONS = [
    "All figures describe the past. They are not forecasts, and this is not investment advice.",
    "Daily rebalancing with zero costs is an idealisation. Real trading would pay brokerage, taxes and spreads.",
    "The assets were chosen today, knowing they survived and grew. This selection bias flatters returns.",
    "Volatility and correlation are averages over the whole period. Both change, especially in a crisis.",
    "Scaling volatility by the square root of time assumes daily returns are unrelated to each other.",
    "Volatility treats gains and losses alike and does not describe extreme losses.",
]
RELIANCE_DEMERGER_NOTE = (
    "Prices assume dividends are reinvested. Yahoo's 20 Jul 2023 Reliance demerger adjustment is known to be imperfect."
)
LIMITATIONS = [*GENERAL_LIMITATIONS, RELIANCE_DEMERGER_NOTE]


def with_names(analysis: PortfolioAnalysis, names: dict[str, str]) -> PortfolioAnalysis:
    """The same results, labelled with company names instead of tickers."""
    return PortfolioAnalysis(
        weights=analysis.weights.rename(names),
        returns=analysis.returns.rename(columns=names),
        wealth=analysis.wealth.rename(columns=names),
        performance=analysis.performance.rename(index=names),
        covariance=analysis.covariance.rename(index=names, columns=names),
        correlation=analysis.correlation.rename(index=names, columns=names),
        risk=analysis.risk.rename(index=names),
        days_per_year=analysis.days_per_year,
    )


def performance_table(performance: pd.DataFrame) -> pd.DataFrame:
    """Performance figures formatted for reading."""
    def percent(column: str) -> list[str]:
        return [f"{value:.1%}" for value in performance[column]]

    def dates(column: str, if_missing: str) -> list[str]:
        return [if_missing if pd.isna(d) else f"{d:%d %b %Y}" for d in performance[column]]

    return pd.DataFrame(
        {
            "Asset": performance.index,
            "Total return": percent("total_return"),
            "Annualised return": percent("annualised_return"),
            "Annualised volatility": percent("annualised_volatility"),
            "Maximum drawdown": percent("max_drawdown"),
            "Peak": dates("drawdown_peak", "-"),
            "Trough": dates("drawdown_trough", "-"),
            "Recovered": dates("drawdown_recovery", "Not yet"),
            "Best day": percent("best_day"),
            "Worst day": percent("worst_day"),
        }
    )


def risk_table(risk: pd.DataFrame) -> pd.DataFrame:
    """Risk contributions, largest first, with a total row."""
    ordered = risk.sort_values("share_of_risk", ascending=False)
    table = pd.DataFrame(
        {
            "Asset": ordered.index,
            "Weight": [f"{v:.1%}" for v in ordered["weight"]],
            "Own volatility": [f"{v:.1%}" for v in ordered["volatility"]],
            "Contribution to volatility": [f"{v:.2%}" for v in ordered["risk_contribution"]],
            "Share of risk": [f"{v:.1%}" for v in ordered["share_of_risk"]],
        }
    )
    table.loc[len(table)] = [
        "Total", f"{risk['weight'].sum():.1%}", "-",
        f"{risk['risk_contribution'].sum():.2%}", f"{risk['share_of_risk'].sum():.1%}",
    ]
    return table


def matrix_table(matrix: pd.DataFrame, decimals: int) -> pd.DataFrame:
    """A covariance or correlation matrix formatted for reading."""
    text = (matrix.round(decimals) + 0.0).map(lambda value: f"{value:.{decimals}f}")
    return text.rename_axis("Asset").reset_index()


def core_assumptions(analysis: PortfolioAnalysis, source_note: str = "Source: clean prices saved by Stage 1b only.") -> list[str]:
    """Portfolio return and annualisation conventions, reusable across reports."""
    dates = analysis.wealth.index
    days, year = len(analysis.returns), analysis.days_per_year
    calendar_years = (dates[-1] - dates[0]).days / 365.25
    growth = analysis.wealth["Portfolio"].iloc[-1] / analysis.wealth["Portfolio"].iloc[0]
    return [
        f"Period: {dates[0]:%d %b %Y} to {dates[-1]:%d %b %Y}, {days} daily returns, in INR.",
        source_note,
        "Returns are simple daily returns. Portfolio return = sum of weight x asset return.",
        "Weights are fixed in advance and restored at every close, with zero transaction costs.",
        f"One year = {year} trading days. Return = (1 + total return)^({year}/days) - 1. "
        f"Volatility = daily standard deviation x square root of {year}.",
        f"The data really has {days / calendar_years:.1f} sessions a year. Using calendar time instead, "
        f"the portfolio's annual return would be {growth ** (1 / calendar_years) - 1:.1%}.",
    ]


def assumptions(analysis: PortfolioAnalysis) -> list[str]:
    """The conventions behind the numbers, with their actual effect."""
    return [
        *core_assumptions(analysis),
        "Losses and drawdowns are shown as negative numbers.",
    ]


def build_html(named: PortfolioAnalysis) -> str:
    """The interactive Stage 2 report."""
    portfolio = named.performance.loc["Portfolio"]
    top = named.risk["share_of_risk"].idxmax()
    average_volatility = (named.weights * named.risk["volatility"]).sum()
    tiles = [
        ("Annualised return", f"{portfolio['annualised_return']:.1%}"),
        ("Annualised volatility", f"{portfolio['annualised_volatility']:.1%}"),
        ("Maximum drawdown", f"{portfolio['max_drawdown']:.1%}"),
        ("Largest source of risk", f"{top} ({named.risk.loc[top, 'share_of_risk']:.1%})"),
    ]
    figures = [
        ("Growth of 100 invested", "Dividends reinvested, no costs. Click a name to hide or show it.",
         charts.growth_chart(named.wealth)),
        ("Portfolio drawdown", "Distance below the highest value reached up to that day.",
         charts.drawdown_chart(named.wealth["Portfolio"])),
        ("Share of money and share of risk", "An asset can use more of the risk than of the money.",
         charts.risk_chart(named.risk)),
        ("Correlation of daily returns", "+1 means moving together, 0 means no linear link.",
         charts.correlation_chart(named.correlation)),
    ]
    body = f"""<p>{escape(", ".join(f"{name} {weight:.0%}" if round(weight * 100, 6).is_integer() else f"{name} {weight:.1%}"
                     for name, weight in named.weights.items()))}. Rebalanced daily.</p>
{html_tiles(tiles)}
<section><h2>Performance summary</h2>{html_table(performance_table(named.performance))}</section>
{html_figures(figures)}
<section><h2>Risk contributions</h2>
<p>The average of the assets' own volatilities, by weight, is {average_volatility:.1%}. The portfolio's is
{portfolio['annualised_volatility']:.1%} because the assets do not move together perfectly.</p>
{html_table(risk_table(named.risk))}</section>
<section><h2>Annualised covariance matrix</h2>{html_table(matrix_table(named.covariance, 4))}</section>
<section><h2>Assumptions</h2>{html_list(assumptions(named))}</section>
<section><h2>Limitations</h2>{html_list(LIMITATIONS)}</section>"""
    return html_page("RiskLens portfolio report", body)


def build_markdown(named: PortfolioAnalysis) -> str:
    """The same numbers as plain text, for GitHub or a case study."""
    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) + "\n"

    return "\n".join(
        [
            "# RiskLens portfolio performance summary\n",
            "## Performance\n", to_markdown(performance_table(named.performance)),
            "## Risk contributions\n", to_markdown(risk_table(named.risk)),
            "## Correlation of daily returns\n", to_markdown(matrix_table(named.correlation, 2)),
            "## Annualised covariance\n", to_markdown(matrix_table(named.covariance, 4)),
            "## Assumptions\n", bullets(assumptions(named)),
            "## Limitations\n", bullets(LIMITATIONS),
        ]
    )


def save_results(analysis: PortfolioAnalysis, names: dict[str, str], folder: Path) -> None:
    """Write every Stage 2 output. CSV files keep full precision and ticker names."""
    folder.mkdir(parents=True, exist_ok=True)
    analysis.returns.rename_axis("Date").to_csv(folder / "daily_returns.csv")
    analysis.performance.rename_axis("asset").to_csv(folder / "performance.csv")
    analysis.covariance.to_csv(folder / "covariance_annualised.csv")
    analysis.correlation.to_csv(folder / "correlation.csv")
    analysis.risk.rename_axis("asset").to_csv(folder / "risk_contributions.csv")

    named = with_names(analysis, names)
    (folder / "portfolio_summary.md").write_text(build_markdown(named), encoding="utf-8")
    (folder / "portfolio_report.html").write_text(build_html(named), encoding="utf-8")
