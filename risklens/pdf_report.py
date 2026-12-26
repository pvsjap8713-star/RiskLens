"""Branded, reproducible analyst-grade PDF risk report using lightweight pure-Python fpdf2.

Zero browser/Playwright dependencies so serverless bundles stay fast and small.
Every number comes strictly from the active portfolio payload & snapshot ID.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fpdf import FPDF

NAVY = (16, 32, 60)
BLUE = (27, 100, 190)
MUTED = (90, 107, 132)
LIGHT_BG = (244, 246, 250)
BORDER = (220, 227, 238)
TEXT = (21, 34, 56)
RED = (185, 28, 28)
GREEN = (15, 118, 110)


def _safe(text: Any) -> str:
    """Sanitise Unicode punctuation/symbols to Latin-1 for standard PDF Helvetica fonts."""
    s = str(text if text is not None else "")
    replacements = {
        "\u20b9": "INR ",
        "\u2212": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2192": "->",
        "\u00b7": "|",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00d7": "x",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u2260": "!=",
        "\u03bb": "lambda",
        "\u03c7": "chi",
        "\u00b2": "^2",
        "\u2026": "...",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "replace").decode("latin-1")


def _fmt_pct(val: float | None, digits: int = 2, signed: bool = False) -> str:
    if val is None:
        return "N/A"
    pct = val * 100.0
    sign = "+" if signed and pct > 0 else ""
    return f"{sign}{pct:.{digits}f}%"


def _fmt_inr(amount: float | None) -> str:
    if amount is None:
        return "N/A"
    sign = "-" if amount < 0 else ""
    digits = str(round(abs(float(amount))))
    if len(digits) <= 3:
        return f"INR {sign}{digits}"
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"INR {sign}{','.join([*groups, tail])}"


class _RiskLensPdf(FPDF):
    def __init__(self, version_id: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.version_id = version_id
        self.set_auto_page_break(auto=True, margin=16)
        self.alias_nb_pages()

    def footer(self) -> None:
        self.set_y(-11)
        self.set_draw_color(*BORDER)
        self.line(12, self.get_y() - 1, 198, self.get_y() - 1)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*MUTED)
        self.cell(
            0,
            6,
            _safe(
                f"RiskLens | Market Risk Analytics Report | Snapshot {self.version_id} | "
                f"Educational demo, not investment advice | Page {self.page_no()}/{{nb}}"
            ),
            align="C",
        )


def _section_title(pdf: _RiskLensPdf, title: str, subtitle: str = "") -> None:
    if pdf.get_y() > 258:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*NAVY)
    pdf.cell(0, 6.5, _safe(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*BLUE)
    pdf.set_line_width(0.5)
    pdf.line(12, pdf.get_y(), 54, pdf.get_y())
    pdf.set_line_width(0.2)
    if subtitle:
        pdf.ln(1.5)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(0, 4, _safe(subtitle))
    pdf.ln(2)


def _table_header(pdf: _RiskLensPdf, cols: list[tuple[str, float, str]]) -> None:
    pdf.set_fill_color(*NAVY)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 7.8)
    for label, width, align in cols:
        pdf.cell(width, 6.5, _safe(label), border=0, fill=True, align=align)
    pdf.ln()


def _table_row(pdf: _RiskLensPdf, vals: list[tuple[str, float, str]], stripe: bool = False) -> None:
    pdf.set_fill_color(*(LIGHT_BG if stripe else (255, 255, 255)))
    pdf.set_text_color(*TEXT)
    pdf.set_font("Helvetica", "", 7.8)
    for text, width, align in vals:
        pdf.cell(width, 5.6, _safe(text), border="B", fill=True, align=align)
    pdf.ln()


def build_pdf_report(
    portfolio_payload: dict[str, Any],
    backtest_payload: dict[str, Any] | None = None,
    *,
    generated_at: datetime | None = None,
) -> bytes:
    """Render a branded, reproducible PDF risk report from the active serialized portfolio."""
    meta = portfolio_payload["meta"]
    headline = portfolio_payload["headline"]
    holdings = portfolio_payload["holdings"]
    conc = portfolio_payload["concentration"]
    bench = portfolio_payload.get("benchmark")
    risk_latest = portfolio_payload["risk"]["latest"]
    crises = portfolio_payload["stress"]["crises"]
    scenarios = portfolio_payload["stress"]["scenarios"]
    takeaways = portfolio_payload.get("takeaways") or []
    disclosures = portfolio_payload.get("disclosures") or {}

    stamp = (generated_at or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M UTC")
    title = (
        "Original 5-Asset Demonstration Portfolio"
        if meta.get("isDefaultPortfolio")
        else f"Custom Portfolio ({meta['holdingCount']} Holding{'s' if meta['holdingCount'] != 1 else ''})"
    )

    pdf = _RiskLensPdf(str(meta["versionId"]))
    pdf.set_margins(12, 12, 12)
    pdf.add_page()

    # Hero banner
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, 210, 32, style="F")
    pdf.set_xy(12, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 7, "RISKLENS  |  Portfolio Risk Analysis Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(12)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(210, 222, 240)
    pdf.cell(0, 5.5, _safe(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(12)
    pdf.set_font("Helvetica", "", 7.8)
    pdf.cell(
        0,
        5,
        _safe(
            f"Data: {meta['firstDate']} to {meta['dataThrough']} ({meta['tradingDays']} trading days)  |  "
            f"Snapshot: {meta['versionId']}  |  Generated: {stamp}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_y(37)

    # Metadata strip
    pdf.set_fill_color(*LIGHT_BG)
    pdf.set_draw_color(*BORDER)
    pdf.set_font("Helvetica", "", 7.8)
    pdf.set_text_color(*TEXT)
    pdf.multi_cell(
        186,
        5,
        _safe(
            f"Source: {meta['provider']} (cross-checked vs. official NSE Bhavcopy)  |  "
            f"Mode: {'Amount-wise capital allocation' if meta.get('mode') == 'amount' else 'Percentage allocation'}  |  "
            f"Rebalancing: Fixed-weight daily (zero cost)  |  Risk-free rate: {meta['riskFreeRate']*100:.2f}% p.a.  |  "
            f"EWMA lambda: {meta['ewmaLambda']}"
        ),
        border=1,
        fill=True,
    )
    pdf.ln(3)

    # Executive KPI cards (2 rows x 4 cards)
    kpis = [
        ("TOTAL INVESTMENT", _fmt_inr(meta["portfolioValueInr"]), f"{meta['holdingCount']} holdings"),
        ("ANN. RETURN (PAST)", _fmt_pct(headline["annualisedReturn"], 2), f"Total {_fmt_pct(headline['totalReturn'], 1)}"),
        ("ANN. VOLATILITY", _fmt_pct(headline["annualisedVolatility"], 2), f"Sharpe {headline['sharpe']:.2f}" if headline.get("sharpe") is not None else "Sharpe N/A"),
        ("MAX DRAWDOWN", _fmt_pct(headline["maxDrawdown"], 2), f"{headline.get('drawdownPeak') or ''} -> {headline.get('drawdownTrough') or ''}"),
        ("99% 1D HIST VAR (252D)", _fmt_pct(headline["var99Historical"], 2), _fmt_inr(headline["var99HistoricalInr"])),
        ("99% 1D HIST ES (252D)", _fmt_pct(headline["es99Historical"], 2), _fmt_inr(headline["es99HistoricalInr"])),
        ("LARGEST RISK DRIVER", str(headline["largestRiskContributor"])[:18], f"{_fmt_pct(headline['largestRiskShare'], 1)} of volatility"),
        ("CONCENTRATION (HHI)", f"{conc['hhiWeight']:.2f} ({conc['label']})", f"Eff. N: {conc['effectiveNWeight']:.1f} | Top 3: {_fmt_pct(conc.get('top3Weight'), 1)}"),
    ]
    start_x, start_y, card_w, card_h, gap = 12, pdf.get_y(), 44.5, 17, 2.6
    for idx, (label, val, sub) in enumerate(kpis):
        row, col = divmod(idx, 4)
        x = start_x + col * (card_w + gap)
        y = start_y + row * (card_h + 2.5)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(x, y, card_w, card_h, style="DF")
        pdf.set_xy(x + 2, y + 1.8)
        pdf.set_font("Helvetica", "B", 6.2)
        pdf.set_text_color(*MUTED)
        pdf.cell(card_w - 4, 3.5, _safe(label), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(x + 2)
        pdf.set_font("Helvetica", "B", 9.8)
        pdf.set_text_color(*(BLUE if "VAR" in label or "ES" in label else NAVY))
        pdf.cell(card_w - 4, 5.5, _safe(val), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(x + 2)
        pdf.set_font("Helvetica", "", 6.7)
        pdf.set_text_color(*MUTED)
        pdf.cell(card_w - 4, 3.8, _safe(sub))
    pdf.set_y(start_y + 2 * (card_h + 2.5) + 1)

    # Key takeaways
    if takeaways:
        _section_title(pdf, "Key Risk & Concentration Takeaways")
        pdf.set_font("Helvetica", "", 8.2)
        pdf.set_text_color(*TEXT)
        for note in takeaways:
            pdf.multi_cell(186, 4.4, _safe(f"- {note}"))
            pdf.ln(0.5)

    # Holdings table (top 35 sorted by weight for clean pagination)
    sorted_h = sorted(holdings, key=lambda h: float(h["weight"] or 0.0), reverse=True)
    shown_h = sorted_h[:35]
    sub_h = (
        f"All {len(holdings)} holdings included in calculations."
        if len(holdings) == len(shown_h)
        else f"Showing top {len(shown_h)} of {len(holdings)} holdings by weight; full table is in the ZIP/CSV export."
    )
    _section_title(pdf, "Portfolio Holdings & Risk Contributions", sub_h)
    h_cols = [
        ("Stock / ETF", 62, "L"),
        ("Asset Class", 32, "L"),
        ("Amount (INR)", 32, "R"),
        ("Weight %", 28, "R"),
        ("Risk Share %", 32, "R"),
    ]
    _table_header(pdf, h_cols)
    for i, h in enumerate(shown_h):
        _table_row(
            pdf,
            [
                (f"{h['symbol']} - {h['name'][:26]}", 62, "L"),
                (str(h["assetClass"]), 32, "L"),
                (_fmt_inr(h["amountInr"]), 32, "R"),
                (_fmt_pct(h["weight"], 2), 28, "R"),
                (_fmt_pct(h["shareOfRisk"], 2), 32, "R"),
            ],
            stripe=(i % 2 == 1),
        )
    pdf.set_font("Helvetica", "B", 7.8)
    pdf.set_fill_color(*LIGHT_BG)
    pdf.cell(94, 6, "Total (active applied portfolio)", fill=True, border="T")
    pdf.cell(32, 6, _safe(_fmt_inr(meta["portfolioValueInr"])), fill=True, border="T", align="R")
    pdf.cell(28, 6, "100.00%", fill=True, border="T", align="R")
    pdf.cell(32, 6, "100.00%", fill=True, border="T", align="R")
    pdf.ln(6)

    # Benchmark comparison
    if bench:
        _section_title(pdf, f"Benchmark Comparison - {bench['label']}", bench["disclaimer"])
        b_cols = [
            ("Matched Days", 28, "R"),
            ("Port. Ann. Ret", 28, "R"),
            ("Bench. Ann. Ret", 28, "R"),
            ("Excess Ret", 24, "R"),
            ("Beta", 20, "R"),
            ("Tracking Error", 30, "R"),
            ("Info Ratio", 28, "R"),
        ]
        _table_header(pdf, b_cols)
        _table_row(
            pdf,
            [
                (str(bench["matchedDays"]), 28, "R"),
                (_fmt_pct(bench["portfolioAnnReturn"], 2), 28, "R"),
                (_fmt_pct(bench["benchmarkAnnReturn"], 2), 28, "R"),
                (_fmt_pct(bench["activeReturnAnn"], 2, True), 24, "R"),
                (f"{bench['beta']:.2f}" if bench.get("beta") is not None else "N/A", 20, "R"),
                (_fmt_pct(bench["trackingError"], 2), 30, "R"),
                (f"{bench['informationRatio']:.2f}" if bench.get("informationRatio") is not None else "N/A", 28, "R"),
            ],
        )

    # Next-day VaR & ES (252-day window, 99% & 95%)
    _section_title(
        pdf,
        "Next-Day Value at Risk & Expected Shortfall (Model Estimates, 252-day Window)",
        "Positive figures indicate potential one-day loss magnitudes. VaR is a threshold estimate, NOT the worst possible loss.",
    )
    r_cols = [
        ("Confidence", 24, "L"),
        ("Model", 30, "L"),
        ("VaR %", 24, "R"),
        ("VaR (INR)", 38, "R"),
        ("ES %", 24, "R"),
        ("ES (INR)", 46, "R"),
    ]
    _table_header(pdf, r_cols)
    rows_252 = [r for r in risk_latest if int(r["window"]) == 252]
    for i, r in enumerate(rows_252):
        _table_row(
            pdf,
            [
                (f"{round(float(r['confidence']) * 100)}%", 24, "L"),
                (str(r["model"]), 30, "L"),
                (_fmt_pct(float(r["var"]), 2), 24, "R"),
                (_fmt_inr(float(r["var_inr"])), 38, "R"),
                (_fmt_pct(float(r["es"]), 2), 24, "R"),
                (_fmt_inr(float(r["es_inr"])), 46, "R"),
            ],
            stripe=(i % 2 == 1),
        )

    # Historical crises
    _section_title(pdf, "Historical Market Crises (Realised Past Episodes)", "Replayed using active fixed daily-rebalanced weights. Not a forecast.")
    c_cols = [("Crisis", 54, "L"), ("Period", 46, "L"), ("Days", 14, "R"), ("Return %", 24, "R"), ("Impact (INR)", 48, "R")]
    _table_header(pdf, c_cols)
    for i, c in enumerate(crises):
        _table_row(
            pdf,
            [
                (str(c["crisis"]), 54, "L"),
                (f"{c['start']} to {c['end']}", 46, "L"),
                (str(c["trading_days"]), 14, "R"),
                (_fmt_pct(float(c["portfolio_return"]), 1, True), 24, "R"),
                (_fmt_inr(float(c["portfolio_return"]) * float(meta["portfolioValueInr"])), 48, "R"),
            ],
            stripe=(i % 2 == 1),
        )

    # Hypothetical stress scenarios
    _section_title(pdf, "Hypothetical Stress Scenarios (Invented Assumptions)", "Round-number shocks with no probability attached.")
    s_cols = [("Scenario", 94, "L"), ("Portfolio Return", 38, "R"), ("Impact (INR)", 54, "R")]
    _table_header(pdf, s_cols)
    for i, s in enumerate(scenarios):
        _table_row(
            pdf,
            [
                (str(s["scenario"]), 94, "L"),
                (_fmt_pct(float(s["portfolioReturn"]), 1, True), 38, "R"),
                (_fmt_inr(float(s["portfolioInr"])), 54, "R"),
            ],
            stripe=(i % 2 == 1),
        )

    # Optional same-portfolio backtest summary
    if backtest_payload:
        _section_title(
            pdf,
            f"Statistical Backtesting Summary - {backtest_payload['label']}",
            "Not rejected does NOT prove a model is accurate. Small samples have limited statistical power.",
        )
        bt_cols = [
            ("Conf.", 16, "L"), ("Win.", 14, "L"), ("Model", 28, "L"),
            ("Days", 18, "R"), ("Exp.", 18, "R"), ("Actual", 18, "R"),
            ("Rate", 20, "R"), ("Kupiec p", 24, "R"), ("Verdict", 30, "L"),
        ]
        _table_header(pdf, bt_cols)
        for i, r in enumerate(backtest_payload["results"]):
            p = float(r["kupiec_p"])
            verdict_txt = "REJECTED" if p < float(backtest_payload["significance"]) else "Not rejected"
            _table_row(
                pdf,
                [
                    (f"{round(float(r['confidence']) * 100)}%", 16, "L"),
                    (f"{int(r['window'])}d", 14, "L"),
                    (str(r["model"]), 28, "L"),
                    (str(int(r["days"])), 18, "R"),
                    (f"{float(r['expected']):.1f}", 18, "R"),
                    (str(int(r["exceptions"])), 18, "R"),
                    (_fmt_pct(float(r["rate"]), 2), 20, "R"),
                    ("< 0.001" if p < 0.001 else f"{p:.3f}", 24, "R"),
                    (verdict_txt, 30, "L"),
                ],
                stripe=(i % 2 == 1),
            )

    # Disclosures & limitations
    _section_title(pdf, "Methodology Disclosures & Limitations")
    pdf.set_font("Helvetica", "", 7.6)
    pdf.set_text_color(*MUTED)
    key_disclosures = [
        "Historical annualised return is descriptive past performance, not a forecast of future returns.",
        "99% one-day VaR is an estimated loss threshold, not the maximum possible loss.",
        "Capital-allocation amounts represent fixed-weight daily-rebalanced weights, not verified share lots or realised personal returns.",
        "Market data originates from Yahoo Finance (personal/educational use only), cross-checked against official NSE Bhavcopy files.",
        *(disclosures.get("limitations") or [])[:5],
    ]
    for item in key_disclosures:
        pdf.multi_cell(186, 4, _safe(f"- {item}"))
        pdf.ln(0.4)

    return bytes(pdf.output())
