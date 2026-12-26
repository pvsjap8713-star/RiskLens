"""The VaR backtesting report."""

from dataclasses import dataclass
from html import escape

import pandas as pd

from risklens import stage4_charts as charts
from risklens.backtesting import basel_traffic_light, common_dates, es_backtest
from risklens.html_page import html_figures, html_list, html_page, html_table, html_tiles
from risklens.report import to_markdown
from risklens.risk_models import MODELS


@dataclass
class BacktestAnalysis:
    aligned: pd.DataFrame  # every forecast beside its outcome
    results: pd.DataFrame  # one row of tests per model, window and confidence level
    yearly: dict[float, pd.DataFrame]  # exceptions per year, by confidence level
    power: pd.DataFrame
    window: int  # headline window
    significance: float
    weights: pd.Series  # the portfolio that was tested


def p_text(value: float) -> str:
    if pd.isna(value):
        return "not calculable"
    return "< 0.001" if value < 0.001 else f"{value:.3f}"


def outcome(p_value: float, significance: float) -> str:
    """Words that never claim more than a test can show."""
    if pd.isna(p_value):
        return "Not calculable"
    return "REJECTED" if p_value < significance else "Not rejected"


def coverage_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Exception counts, the Kupiec LR test, and (when present) the exact binomial test."""
    data = analysis.results
    table = pd.DataFrame({
        "Confidence": [f"{v:.0%}" for v in data["confidence"]],
        "Window": [f"{v} days" for v in data["window"]],
        "Model": data["model"],
        "Forecasts": data["days"].astype(str),
        "Expected exceptions": [f"{v:.1f}" for v in data["expected"]],
        "Actual exceptions": data["exceptions"].astype(str),
        "Exception rate": [f"{v:.2%}" for v in data["rate"]],
        "Kupiec LR": [f"{v:.2f}" for v in data["kupiec_lr"]],
        "p-value": [p_text(v) for v in data["kupiec_p"]],
        "Correct rate?": [outcome(v, analysis.significance) for v in data["kupiec_p"]],
    })
    if "binomial_p" in data.columns:
        table.insert(9, "Exact binomial p", [p_text(v) for v in data["binomial_p"]])
    return table


def compact_coverage_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Compact Kupiec + exact binomial table sized to fit laptop screens without scrolling."""
    data = analysis.results
    table = pd.DataFrame({
        "Conf.": [f"{v:.0%}" for v in data["confidence"]],
        "Window": [f"{v}d" for v in data["window"]],
        "Model": data["model"],
        "Days": data["days"].astype(str),
        "Exp.": [f"{v:.1f}" for v in data["expected"]],
        "Actual": data["exceptions"].astype(str),
        "Rate": [f"{v:.2%}" for v in data["rate"]],
        "LR": [f"{v:.2f}" for v in data["kupiec_lr"]],
        "Kupiec p": [p_text(v) for v in data["kupiec_p"]],
        "Verdict": [outcome(v, analysis.significance) for v in data["kupiec_p"]],
    })
    if "binomial_p" in data.columns:
        table.insert(9, "Binom p", [p_text(v) for v in data["binomial_p"]])
    return table


def compact_clustering_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Compact Christoffersen table using simulated p-values (fits laptop widths cleanly)."""
    data = analysis.results

    def rate(values) -> list[str]:
        return ["-" if pd.isna(v) else f"{v:.1%}" for v in values]

    return pd.DataFrame({
        "Conf.": [f"{v:.0%}" for v in data["confidence"]],
        "Window": [f"{v}d" for v in data["window"]],
        "Model": data["model"],
        "Pairs": data["pairs"].astype(str),
        "After quiet": rate(data["rate_after_quiet_day"]),
        "After exc.": rate(data["rate_after_exception"]),
        "Indep. p": [p_text(v) for v in data["independence_p_simulated"]],
        "CC p": [p_text(v) for v in data["conditional_p_simulated"]],
        "Verdict": [outcome(v, analysis.significance) for v in data["conditional_p_simulated"]],
    })


def clustering_comparison_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Compact textbook chi-square vs. simulated p-value comparison for the dashboard expander."""
    data = analysis.results
    return pd.DataFrame({
        "Conf.": [f"{v:.0%}" for v in data["confidence"]],
        "Window": [f"{v}d" for v in data["window"]],
        "Model": data["model"],
        "Pairs": data["pairs"].astype(str),
        "Indep. p (χ²)": [p_text(v) for v in data["independence_p"]],
        "Indep. p (sim)": [p_text(v) for v in data["independence_p_simulated"]],
        "CC p (χ²)": [p_text(v) for v in data["conditional_p"]],
        "CC p (sim)": [p_text(v) for v in data["conditional_p_simulated"]],
        "Verdict": [outcome(v, analysis.significance) for v in data["conditional_p_simulated"]],
    })


def basel_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Basel 250-day 99% VaR traffic-light zones for the headline estimation window."""
    traffic = basel_traffic_light(analysis.aligned, analysis.window, confidence=0.99, days=250)
    if traffic.empty:
        return pd.DataFrame()
    return pd.DataFrame({
        "Model": traffic["model"],
        "Window": f"{analysis.window} days",
        "Forecasts": traffic["days"].astype(str),
        "Period": [f"{s:%d %b %Y} to {e:%d %b %Y}" for s, e in zip(traffic["first_date"], traffic["last_date"])],
        "99% exceptions": traffic["exceptions"].astype(str),
        "Basel zone": traffic["zone"],
        "Capital multiplier": ["-" if pd.isna(v) else f"{v:.2f}x" for v in traffic["multiplier"]],
    })


def clustering_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Christoffersen tests, with textbook and simulated p-values."""
    data = analysis.results

    def rate(values) -> list[str]:
        return ["-" if pd.isna(v) else f"{v:.1%}" for v in values]

    return pd.DataFrame({
        "Confidence": [f"{v:.0%}" for v in data["confidence"]],
        "Window": [f"{v} days" for v in data["window"]],
        "Model": data["model"],
        "Back-to-back exceptions": data["pairs"].astype(str),
        "Rate after a quiet day": rate(data["rate_after_quiet_day"]),
        "Rate after an exception": rate(data["rate_after_exception"]),
        "Independence p (textbook)": [p_text(v) for v in data["independence_p"]],
        "Independence p (simulated)": [p_text(v) for v in data["independence_p_simulated"]],
        "Independent?": [outcome(v, analysis.significance) for v in data["independence_p_simulated"]],
        "Conditional coverage p (textbook)": [p_text(v) for v in data["conditional_p"]],
        "Conditional coverage p (simulated)": [p_text(v) for v in data["conditional_p_simulated"]],
        "Correct overall?": [outcome(v, analysis.significance) for v in data["conditional_p_simulated"]],
    })


def es_table(analysis: BacktestAnalysis) -> pd.DataFrame:
    """Acerbi-Szekely Z1 (severity) and Z2 (count + severity) Expected Shortfall diagnostics."""
    results = es_backtest(analysis.aligned)
    if results.empty:
        return pd.DataFrame()
    return pd.DataFrame({
        "Confidence": [f"{v:.0%}" for v in results["confidence"]],
        "Window": [f"{v} days" for v in results["window"]],
        "Model": results["model"],
        "Exc.": results["exceptions"].astype(str),
        "Mean L/ES": ["-" if pd.isna(v) else f"{v:.2f}x" for v in results["mean_loss_over_es"]],
        "Max L/ES": ["-" if pd.isna(v) else f"{v:.2f}x" for v in results["max_loss_over_es"]],
        "Z1": ["-" if pd.isna(v) else f"{v:+.2f}" for v in results["z1"]],
        "Z2": ["-" if pd.isna(v) else f"{v:+.2f}" for v in results["z2"]],
        "Ref 5%": [f"{v:+.2f}" for v in results["normal_ref_5pct"]],
        "Signal": [
            "Below ref" if (pd.notna(z) and z < ref) else "Within ref"
            for z, ref in zip(results["z2"], results["normal_ref_5pct"])
        ],
    })


def yearly_table(yearly: pd.DataFrame) -> pd.DataFrame:
    table = yearly.assign(expected=[f"{v:.1f}" for v in yearly["expected"]]).astype(str)
    return table.rename(columns={"year": "Year", "days": "Forecasts", "expected": "Expected"})


def power_table(power: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Confidence": [f"{v:.0%}" for v in power["confidence"]],
        "Forecasts": power["days"].astype(str),
        "Expected exceptions": [f"{v:.1f}" for v in power["expected"]],
        "Counts not rejected": [
            f"{low} to {high}" for low, high in zip(power["fewest_not_rejected"], power["most_not_rejected"])],
        "Chance of catching a model with double the promised rate": [f"{v:.0%}" for v in power["chance_of_catching"]],
    })


MIN_DAYS_FOR_WORST_YEAR = 30  # ignore tiny partial years when computing exception ratios


def findings(analysis: BacktestAnalysis) -> list[str]:
    """Plain statements worked out from the results."""
    data, items = analysis.results, []

    def names(rows: pd.DataFrame, last: str = "and") -> str:
        parts = [f"{r.model} {r.window} days ({r.rate:.2%})" for r in rows.itertuples()]
        return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} {last} {parts[-1]}"

    for level, part in data.groupby("confidence", sort=False):
        promised = 1 - level
        rejected = part[part["kupiec_p"] < analysis.significance]
        kept = part[part["kupiec_p"] >= analysis.significance]
        if rejected.empty:
            items.append(f"{level:.0%} VaR: the Kupiec test rejects no model. Exception rates run from "
                         f"{part['rate'].min():.2%} to {part['rate'].max():.2%} against a promised {promised:.0%}.")
        else:
            text = f"{level:.0%} VaR: the Kupiec test rejects {names(rejected)} against a promised {promised:.0%}."
            if not kept.empty:
                text += f" It does not reject {names(kept, "or")}."
            items.append(text)
            if (rejected["rate"] > promised).all():
                items.append(f"Every rejected {level:.0%} model had too many exceptions, so it understated risk.")
    clustered = data[data["independence_p_simulated"] < analysis.significance]
    if clustered.empty:
        items.append("The independence test finds no significant next-day clustering in any model. With so few "
                     "back-to-back exceptions, this is weak evidence, not proof of independence.")
    else:
        items.append(f"The independence test finds next-day clustering in: {names(clustered)}.")
    for level, yearly in analysis.yearly.items():
        models = [m for m in MODELS if m in yearly.columns]
        eligible = yearly[yearly["days"] >= MIN_DAYS_FOR_WORST_YEAR]
        if eligible.empty:
            eligible = yearly
        ratio = eligible[models].max(axis=1) / eligible["expected"]
        worst = eligible.loc[ratio.idxmax()]
        items.append(f"{level:.0%} exceptions are uneven over time. The worst year was {int(worst['year'])}, with up to "
                     f"{int(worst[models].max())} exceptions against {worst['expected']:.1f} expected "
                     f"({analysis.window}-day window).")
    return items


def method() -> list[str]:
    return [
        "Alignment: the forecast for day t uses returns up to the previous trading day. It is compared only with the "
        "loss of day t. aligned_forecasts.csv lists both dates for every forecast.",
        "Exception: the loss is greater than the VaR forecast.",
        "All models and windows are compared on the same dates.",
        "Kupiec test: is the number of exceptions consistent with the promised rate?",
        "Christoffersen independence test: is an exception more likely on the day after another one?",
        "Conditional coverage test: both questions together. Its statistic is the sum of the other two.",
        "Textbook p-values use the chi-square distribution, which needs many exceptions. The simulated p-values use "
        "5,000 random samples and do not need that, so the conclusions on clustering use them.",
    ]


def limits(analysis: BacktestAnalysis) -> list[str]:
    year = analysis.power.iloc[0]
    return [
        "'Not rejected' does not mean accurate. It means the data did not provide enough evidence against the model.",
        f"Small samples hide bad models. With {int(year['days'])} forecasts at {year['confidence']:.0%}, the Kupiec test "
        f"would catch a model with twice the promised exceptions only {year['chance_of_catching']:.0%} of the time.",
        "The independence test sees only consecutive days. Exceptions two or three days apart are missed.",
        "VaR backtests count exceptions but ignore their size. The Acerbi-Szekely Z1/Z2 table evaluates ES severity "
        "and joint coverage against a simulated normal-return reference cutoff (not an exact distribution-free p-value).",
        "The models share the same returns, so their results are not separate pieces of evidence. With this many "
        "tests, an occasional rejection by chance is also likely.",
        "The assets and weights were chosen with hindsight. The results describe this portfolio and period only.",
        "A test looks at the whole period. A model can have the right average and still fail in a crisis.",
    ]


def build_html(analysis: BacktestAnalysis, portfolio: str | None = None) -> str:
    """portfolio: optional description of the tested portfolio, shown at the top."""
    data, window = analysis.results, analysis.window
    levels = list(data["confidence"].unique())
    headline = data.query("window == @window and confidence == @levels[0]")
    tiles = [
        (f"{r.model} {levels[0]:.0%} VaR, {window} days",
         f"{r.exceptions} exceptions, {r.expected:.0f} expected") for r in headline.itertuples()
    ]
    compared = common_dates(analysis.aligned)  # the same dates as in the tables
    figures = [("Exception rates", "Dashed line: promised rate. Green band: rates the Kupiec test does not reject.",
                charts.rates_chart(data, analysis.power))]
    for size in sorted(data["window"].unique()):
        for level in levels:
            figures.append((
                f"Actual losses and {level:.0%} VaR, {size}-day window",
                "Red dots are days on which the loss was greater than the forecast made the day before.",
                charts.exceptions_chart(compared, size, level)))
    yearly = "".join(
        f"<section><h2>{level:.0%} exceptions by year, {window}-day window</h2>"
        "<p>Includes forecasts from before the common comparison period.</p>"
        f"{html_table(yearly_table(table))}</section>"
        for level, table in analysis.yearly.items())
    basel = basel_table(analysis)
    basel_section = (
        f"<section><h2>Basel traffic light (latest 250 days, 99% VaR)</h2>"
        "<p>Regulatory zone: Green (0 to 4 exceptions), Yellow (5 to 9), Red (10 or more).</p>"
        f"{html_table(basel)}</section>"
        if not basel.empty else ""
    )
    es_summary = es_table(analysis)
    es_section = (
        f"<section><h2>Expected Shortfall backtest (Acerbi-Szekely Z1 &amp; Z2)</h2>"
        "<p>Positive-loss convention: 0 = calibrated, negative = understated tail risk. "
        "Z1 checks loss severity given an exception; Z2 checks count and severity together. "
        "Ref 5% is the 5th-percentile Z2 value under i.i.d. normal returns (reference benchmark only).</p>"
        f"{html_table(es_summary)}</section>"
        if not es_summary.empty else ""
    )
    tested = f"<p><b>Tested portfolio:</b> {escape(portfolio)}</p>" if portfolio else ""
    body = f"""{tested}<p>{data['days'].iloc[0]} one-day forecasts, {data['first_date'].iloc[0]:%d %b %Y} to
{data['last_date'].iloc[0]:%d %b %Y}. Significance level {analysis.significance:.0%}.</p>
{html_tiles(tiles)}
<section><h2>Findings</h2>{html_list(findings(analysis))}</section>
{basel_section}
<section><h2>Exception rates and Kupiec test</h2>{html_table(coverage_table(analysis))}</section>
{es_section}
<section><h2>Clustering: Christoffersen tests</h2>{html_table(clustering_table(analysis))}</section>
{html_figures(figures)}
{yearly}
<section><h2>What can the Kupiec test detect?</h2>
<p>Calculated exactly. The last column shows how often a clearly bad model would be caught.</p>
{html_table(power_table(analysis.power))}</section>
<section><h2>Method</h2>{html_list(method())}</section>
<section><h2>Limitations</h2>{html_list(limits(analysis))}</section>"""
    return html_page("RiskLens VaR backtesting report", body)


def build_markdown(analysis: BacktestAnalysis) -> str:
    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) + "\n"

    basel = basel_table(analysis)
    es_summary = es_table(analysis)
    parts = ["# RiskLens VaR backtesting summary\n", "## Findings\n", bullets(findings(analysis))]
    if not basel.empty:
        parts += ["## Basel traffic light (latest 250 days, 99% VaR)\n", to_markdown(basel)]
    parts += ["## Exception rates and Kupiec test\n", to_markdown(coverage_table(analysis))]
    if not es_summary.empty:
        parts += ["## Expected Shortfall backtest (Acerbi-Szekely Z1 & Z2)\n", to_markdown(es_summary)]
    parts += ["## Christoffersen tests\n", to_markdown(clustering_table(analysis))]
    for level, table in analysis.yearly.items():
        parts += [f"## {level:.0%} exceptions by year, {analysis.window}-day window\n", to_markdown(yearly_table(table))]
    parts += ["## What can the Kupiec test detect?\n", to_markdown(power_table(analysis.power)),
              "## Method\n", bullets(method()), "## Limitations\n", bullets(limits(analysis))]
    return "\n".join(parts)
