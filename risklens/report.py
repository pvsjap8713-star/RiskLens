"""Write the data-quality report as a Markdown file."""

from pathlib import Path

import pandas as pd

from risklens.cleaning import CleaningResult
from risklens.validation import find_stale_prices, simple_returns


def explain_issue(issue, result: CleaningResult) -> tuple[str, str]:
    """Return (investigation, treatment) for one issue flagged in the raw data."""
    still_open = result.unresolved
    if ((still_open["check"] == issue.check) & (still_open["ticker"] == issue.ticker)
            & (still_open["date"] == issue.date)).any():
        return "Not explained yet", "UNRESOLVED: investigate before use"

    changes = result.log[result.log["date"] == issue.date]
    if issue.ticker != "ALL":
        changes = changes[changes["ticker"].isin([issue.ticker, "ALL"])]
    if not changes.empty:
        reasons = "; ".join(changes["reason"].unique())
        treatments = "; ".join(changes["treatment"].unique())
        return reasons, treatments
    if issue.check == "dates_not_sorted":
        return "Rows were out of time order", "sorted by date"
    if issue.check == "large_move" and issue.date in result.prices.index:
        new_move = simple_returns(result.prices).at[issue.date, issue.ticker]
        return f"Clean one-day move is {new_move:+.2%}", "price kept; neighbouring error fixed or move confirmed"
    return "No longer present after cleaning", "none needed"


def to_markdown(table: pd.DataFrame) -> str:
    """Turn a DataFrame into a Markdown table."""
    def show(value) -> str:
        if pd.isna(value):
            return "-"
        if isinstance(value, pd.Timestamp):
            return f"{value:%Y-%m-%d}"
        return f"{value:.4f}" if isinstance(value, float) else str(value)

    if table.empty:
        return "None.\n"
    lines = ["| " + " | ".join(table.columns) + " |", "|" + " --- |" * len(table.columns)]
    lines += ["| " + " | ".join(show(v) for v in row) + " |" for row in table.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def write_report(
    raw: pd.DataFrame, raw_issues: pd.DataFrame, result: CleaningResult, file: Path
) -> None:
    """Record what was flagged, what was found and what was done."""
    flagged = raw_issues.copy()
    explained = [explain_issue(issue, result) for issue in raw_issues.itertuples()]
    flagged["investigation"] = [e[0] for e in explained]
    flagged["treatment"] = [e[1] for e in explained]

    repeats = pd.DataFrame(
        {"raw": find_stale_prices(raw), "clean": find_stale_prices(result.prices)}
    ).rename_axis("ticker").reset_index()

    status = "PASSED: no unresolved issues" if result.unresolved.empty else "FAILED: unresolved issues"
    sections = [
        "# RiskLens data-quality report\n",
        f"**Status: {status}**\n",
        f"- Raw table: {raw.shape[0]} rows, {raw.index.min():%Y-%m-%d} to {raw.index.max():%Y-%m-%d}",
        f"- Clean table: {result.prices.shape[0]} rows",
        f"- Changes made: {len(result.log)}\n",
        "## 1. Observations flagged by the automatic checks\n",
        to_markdown(flagged),
        "## 2. Every change made\n",
        "Some errors are too small for the checks. They were found by comparing Yahoo with NSE "
        "daily files; see docs/data_investigation.md. Source links are in cleaning_log.csv.\n",
        to_markdown(result.log.drop(columns="source")),
        "## 3. Repeated prices (days equal to the previous day)\n",
        "Information only. A repeat is not an error by itself.\n",
        to_markdown(repeats),
        "## 4. Unresolved issues\n",
        to_markdown(result.unresolved),
    ]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("\n".join(sections), encoding="utf-8")
