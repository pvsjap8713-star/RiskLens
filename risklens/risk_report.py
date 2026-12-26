"""Save the Stage 3 results: CSV tables, a Markdown summary and an HTML report."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from risklens import risk_charts as charts
from risklens import risk_models as models
from risklens.html_page import html_figures, html_list, html_page, html_table, html_tiles
from risklens.report import to_markdown

OUTPUT_FILES = [
    "latest_risk.csv", "rolling_risk.csv", "window_comparison.csv", "sampling_uncertainty.csv",
    "distribution_shape.csv", "risk_summary.md", "risk_report.html",
]


@dataclass
class RiskAnalysis:
    returns: pd.Series
    rolling: pd.DataFrame
    latest: pd.DataFrame
    window_comparison: pd.DataFrame
    uncertainty: pd.DataFrame
    shape: pd.DataFrame
    windows: tuple[int, ...]
    confidence_levels: tuple[float, ...]
    decay: float
    portfolio_value: float


def analyse_risk(
    returns: pd.Series, windows: tuple[int, ...], confidence_levels: tuple[float, ...],
    decay: float, portfolio_value: float,
) -> RiskAnalysis:
    """Run every Stage 3 calculation on daily portfolio returns."""
    estimates = models.estimate_risk(returns, windows, confidence_levels, decay)
    return RiskAnalysis(
        returns=returns,
        rolling=models.add_rupee_losses(estimates.rolling, portfolio_value),
        latest=models.add_rupee_losses(estimates.latest, portfolio_value),
        window_comparison=models.compare_windows(estimates.rolling),
        uncertainty=models.sampling_uncertainty(returns, windows, confidence_levels),
        shape=models.distribution_shape(returns, windows),
        windows=windows, confidence_levels=confidence_levels, decay=decay, portfolio_value=portfolio_value,
    )


def rupees(amount: float) -> str:
    """Whole rupees with Indian digit grouping: 1000000 -> INR 10,00,000."""
    sign, digits = ("-" if amount < 0 else ""), str(round(abs(amount)))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"INR {sign}{','.join([*groups, tail])}"


def latest_table(analysis: RiskAnalysis) -> pd.DataFrame:
    """Next-day estimates formatted for reading."""
    data = analysis.latest
    return pd.DataFrame(
        {
            "Confidence": [f"{v:.0%}" for v in data["confidence"]],
            "Window": [f"{v} days" for v in data["window"]],
            "Model": data["model"],
            "VaR": [f"{v:.2%}" for v in data["var"]],
            "VaR in rupees": [rupees(v) for v in data["var_inr"]],
            "ES": [f"{v:.2%}" for v in data["es"]],
            "ES in rupees": [rupees(v) for v in data["es_inr"]],
        }
    )


def window_table(comparison: pd.DataFrame) -> pd.DataFrame:
    columns = {
        "average_var": "Average VaR", "lowest_var": "Lowest VaR", "highest_var": "Highest VaR",
        "average_es": "Average ES", "highest_es": "Highest ES",
    }
    table = pd.DataFrame(
        {
            "Confidence": [f"{v:.0%}" for v in comparison["confidence"]],
            "Model": comparison["model"],
            "Window": [f"{v} days" for v in comparison["window"]],
        }
    )
    for column, title in columns.items():
        table[title] = [f"{v:.2%}" for v in comparison[column]]
    return table


def uncertainty_table(uncertainty: pd.DataFrame) -> pd.DataFrame:
    def spread(row, name: str) -> str:
        return f"{getattr(row, name + '_low'):.2%} to {getattr(row, name + '_high'):.2%}"

    rows = [
        {
            "Confidence": f"{row.confidence:.0%}", "Window": f"{row.window} days",
            "Expected days beyond VaR": f"{row.expected_tail_days:.1f}", "Days averaged in ES": str(row.days_in_es),
            "Historical VaR": f"{row.var:.2%}", "VaR 90% range": spread(row, "var"),
            "Historical ES": f"{row.es:.2%}", "ES 90% range": spread(row, "es"),
        }
        for row in uncertainty.itertuples()
    ]
    return pd.DataFrame(rows)


def compact_uncertainty_table(uncertainty: pd.DataFrame) -> pd.DataFrame:
    """Compact bootstrap uncertainty table sized to fit laptop widths without clipping."""
    def spread(row, name: str) -> str:
        return f"{getattr(row, name + '_low'):.2%}–{getattr(row, name + '_high'):.2%}"

    return pd.DataFrame([
        {
            "Conf.": f"{row.confidence:.0%}",
            "Window": f"{row.window}d",
            "Exp. tail": f"{row.expected_tail_days:.1f}",
            "In ES": str(row.days_in_es),
            "VaR": f"{row.var:.2%}",
            "VaR 90% CI": spread(row, "var"),
            "ES": f"{row.es:.2%}",
            "ES 90% CI": spread(row, "es"),
        }
        for row in uncertainty.itertuples()
    ])


def shape_table(shape: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Period": shape["period"],
            "Daily mean": [f"{v:.3%}" for v in shape["mean"]],
            "Daily volatility": [f"{v:.2%}" for v in shape["volatility"]],
            "Skewness": [f"{v:.2f}" for v in shape["skewness"]],
            "Excess kurtosis": [f"{v:.2f}" for v in shape["excess_kurtosis"]],
            "Worst day": [f"{v:.2%}" for v in shape["worst_day"]],
        }
    )


def model_conventions(analysis: RiskAnalysis) -> list[str]:
    """Model-definition bullets shared by Stage 3 reports and the dashboard."""
    first = analysis.rolling.groupby("window")["date"].min()
    starts = ", ".join(f"{size} days from {day:%d %b %Y}" for size, day in first.items())
    return [
        "Historical: no distribution is assumed. The quantile uses linear interpolation (Excel PERCENTILE.INC). "
        "ES averages every return at or below that quantile.",
        "Normal: sample mean and sample volatility (n - 1) of the window, with a normal distribution.",
        f"EWMA: decay {analysis.decay}, zero mean, normal distribution. The first variance is the sample variance "
        "of the first window. The window length therefore changes only the starting value.",
        f"FHS (Filtered Historical Simulation): standardises each historical return in the window by its prior "
        f"causal EWMA volatility (decay {analysis.decay}), rescales those shocks to the next-day EWMA volatility, "
        "and applies Historical VaR and ES (no normality assumption).",
        f"No look-ahead: each estimate uses returns up to the previous day. Rolling estimates start: {starts}.",
    ]


def conventions(analysis: RiskAnalysis) -> list[str]:
    dates = analysis.returns.index
    return [
        f"Data: {len(dates)} daily portfolio returns, {dates[0]:%d %b %Y} to {dates[-1]:%d %b %Y}, "
        "using today's fixed weights and daily rebalancing.",
        "Horizon: one trading day. The latest estimate is for the first trading day after the data ends.",
        "Sign: VaR and ES are positive numbers for a loss. Returns keep their own sign.",
        "Meaning: 99% VaR is the loss the model expects to be exceeded on 1% of days. It is not the largest "
        "possible loss.",
        *model_conventions(analysis),
        f"Rupee losses are hypothetical: percentage loss x {rupees(analysis.portfolio_value)}.",
    ]


def core_weaknesses(analysis: RiskAnalysis) -> list[str]:
    """Model-weakness bullets applicable in both Stage 3 and the Stage 5 dashboard."""
    row = next(analysis.uncertainty.itertuples())  # headline confidence, shortest window
    full = analysis.shape.iloc[-1]
    return [
        f"A {row.window}-day window is expected to hold only {row.expected_tail_days:.1f} days beyond "
        f"{row.confidence:.0%} VaR. Historical ES here is the average of {row.days_in_es} days.",
        f"Resampling the same {row.window} days gives a 90% range of {row.var_low:.2%} to {row.var_high:.2%} around the "
        f"{row.confidence:.0%} Historical VaR of {row.var:.2%}. It assumes independent days, so the real uncertainty "
        "is probably larger.",
        "Resampling cannot create a loss worse than the worst one in the window, so the upper end is understated.",
        "Historical VaR jumps when a large loss enters the window and again when it leaves, even if the market "
        "has not changed.",
        "A longer window holds more tail days, but it also holds older days that may no longer be relevant.",
        f"Over the full period excess kurtosis is {full['excess_kurtosis']:.1f} (normal: 0). Extreme days are far "
        "more common than the normal distribution allows, so Normal and EWMA can understate 99% losses.",
        "All four models look backwards. None can anticipate the first shock of a crisis.",
    ]


def weaknesses(analysis: RiskAnalysis) -> list[str]:
    return [
        *core_weaknesses(analysis),
        "These estimates have not been backtested. That is Stage 4, so no model can be called accurate yet.",
    ]


def build_html(analysis: RiskAnalysis) -> str:
    """The interactive Stage 3 report."""
    window, level = analysis.windows[0], analysis.confidence_levels[0]
    headline = analysis.latest.query("window == @window and confidence == @level").set_index("model")
    tiles = [
        (f"{model} {level:.0%} VaR", f"{row['var']:.2%} ({rupees(row['var_inr'])})")
        for model, row in headline.iterrows()
    ]
    figures = [
        ("Next-day VaR and Expected Shortfall", f"{window}-day window. Expected Shortfall is always the larger number.",
         charts.latest_chart(analysis.latest, window)),
        ("Rolling one-day-ahead VaR", f"{window}-day window. Each point uses returns up to the day before.",
         charts.rolling_chart(analysis.rolling, "var", window)),
        ("Rolling one-day-ahead Expected Shortfall", f"{window}-day window. Same scale in both panels.",
         charts.rolling_chart(analysis.rolling, "es", window)),
        *[
            (f"{model} VaR: window comparison", f"{level:.0%} confidence, on dates available to every window.",
             charts.window_chart(analysis.rolling, model, level))
            for model in ["Historical", "Normal"]
        ],
        ("Actual returns against the normal curve",
         f"Latest {window} days. Only a few days lie beyond {level:.0%} VaR.",
         charts.distribution_chart(analysis.returns, analysis.latest, window, level)),
    ]
    body = f"""<p>One-day risk of a hypothetical {rupees(analysis.portfolio_value)} portfolio, for the first trading day
after {analysis.returns.index[-1]:%d %b %Y}.</p>
{html_tiles(tiles)}
<section><h2>Next-day estimates</h2>{html_table(latest_table(analysis))}</section>
{html_figures(figures)}
<section><h2>Window comparison</h2>
<p>Averages over {analysis.window_comparison['days'].iloc[0]} common dates.</p>
{html_table(window_table(analysis.window_comparison))}</section>
<section><h2>How uncertain is Historical VaR?</h2>
<p>Middle 90% of 5,000 random resamples of the latest window.</p>
{html_table(uncertainty_table(analysis.uncertainty))}</section>
<section><h2>Are returns normal?</h2><p>A normal distribution has skewness 0 and excess kurtosis 0.</p>
{html_table(shape_table(analysis.shape))}</section>
<section><h2>Conventions</h2>{html_list(conventions(analysis))}</section>
<section><h2>Weaknesses</h2>{html_list(weaknesses(analysis))}</section>"""
    return html_page("RiskLens VaR and Expected Shortfall report", body)


def build_markdown(analysis: RiskAnalysis) -> str:
    """The same numbers as plain text."""
    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) + "\n"

    return "\n".join(
        [
            "# RiskLens VaR and Expected Shortfall summary\n",
            f"## Estimates for the first trading day after {analysis.returns.index[-1]:%d %b %Y}\n",
            to_markdown(latest_table(analysis)),
            "## Window comparison on common dates\n", to_markdown(window_table(analysis.window_comparison)),
            "## Sampling uncertainty of the Historical model\n", to_markdown(uncertainty_table(analysis.uncertainty)),
            "## Shape of returns\n", to_markdown(shape_table(analysis.shape)),
            "## Conventions\n", bullets(conventions(analysis)),
            "## Weaknesses\n", bullets(weaknesses(analysis)),
        ]
    )


def save_risk_results(analysis: RiskAnalysis, folder: Path) -> None:
    """Write every Stage 3 output into folder."""
    analysis.latest.to_csv(folder / "latest_risk.csv", index=False)
    analysis.rolling.to_csv(folder / "rolling_risk.csv", index=False, date_format="%Y-%m-%d")
    analysis.window_comparison.to_csv(folder / "window_comparison.csv", index=False)
    analysis.uncertainty.to_csv(folder / "sampling_uncertainty.csv", index=False)
    analysis.shape.to_csv(folder / "distribution_shape.csv", index=False)
    (folder / "risk_summary.md").write_text(build_markdown(analysis), encoding="utf-8")
    (folder / "risk_report.html").write_text(build_html(analysis), encoding="utf-8")
