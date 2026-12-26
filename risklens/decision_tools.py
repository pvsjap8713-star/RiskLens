"""Pure-Python Phase 3 & Phase 4 analytics: benchmark metrics, takeaways, A/B compare, custom stress.

Zero UI or database imports. Every function uses explicit aligned observation dates and
returns deterministic, rule-based explanations derived strictly from computed outputs.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from risklens import analytics, config, risk_models


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def benchmark_metrics(
    portfolio_returns: pd.Series,
    benchmark_prices: pd.Series,
    *,
    days_per_year: int = config.TRADING_DAYS_PER_YEAR,
    benchmark_label: str = "Nifty 50 ETF Proxy (NIFTYBEES.NS)",
) -> dict[str, Any] | None:
    """Compare portfolio returns against a dividend-adjusted benchmark proxy on exact matched dates."""
    bench_rets = benchmark_prices.pct_change().dropna()
    aligned = pd.concat(
        [portfolio_returns.rename("portfolio"), bench_rets.rename("benchmark")],
        axis=1,
        join="inner",
    ).dropna()
    if len(aligned) < 30:
        return None

    p = aligned["portfolio"]
    b = aligned["benchmark"]
    active = p - b

    p_wealth = analytics.wealth_index(p, aligned.index[0])
    b_wealth = analytics.wealth_index(b, aligned.index[0])

    p_ann_ret = analytics.annualised_return(p, days_per_year)
    b_ann_ret = analytics.annualised_return(b, days_per_year)
    p_ann_vol = analytics.annualised_volatility(p, days_per_year)
    b_ann_vol = analytics.annualised_volatility(b, days_per_year)
    b_mdd = analytics.max_drawdown(b_wealth).size

    var_b = float(b.var(ddof=1))
    cov_pb = float(p.cov(b))
    beta = cov_pb / var_b if var_b > 0 else float("nan")
    corr = float(p.corr(b))
    te_ann = float(active.std(ddof=1) * math.sqrt(days_per_year))
    active_mean_ann = float(active.mean() * days_per_year)
    info_ratio = active_mean_ann / te_ann if te_ann > 0 else float("nan")

    # Compact aligned cumulative series (base 100) for chart overlay.
    step = max(1, len(b_wealth) // 450)
    keep = sorted(set(list(range(0, len(b_wealth), step)) + [len(b_wealth) - 1]))
    series = [
        {
            "date": b_wealth.index[i].strftime("%Y-%m-%d"),
            "portfolio": round(float(p_wealth.iloc[i]), 3),
            "benchmark": round(float(b_wealth.iloc[i]), 3),
        }
        for i in keep
    ]

    return {
        "label": benchmark_label,
        "ticker": "NIFTYBEES.NS",
        "disclaimer": (
            "Dividend-adjusted ETF proxy for Nifty 50 total return (tracks index dividends minus ETF expense ratio); "
            "not the official NSE Nifty 50 TRI CSV."
        ),
        "startDate": aligned.index[0].strftime("%Y-%m-%d"),
        "endDate": aligned.index[-1].strftime("%Y-%m-%d"),
        "matchedDays": int(len(aligned)),
        "portfolioAnnReturn": _finite_or_none(p_ann_ret),
        "benchmarkAnnReturn": _finite_or_none(b_ann_ret),
        "activeReturnAnn": _finite_or_none(p_ann_ret - b_ann_ret),
        "portfolioAnnVolatility": _finite_or_none(p_ann_vol),
        "benchmarkAnnVolatility": _finite_or_none(b_ann_vol),
        "benchmarkMaxDrawdown": _finite_or_none(b_mdd),
        "beta": _finite_or_none(beta),
        "correlation": _finite_or_none(corr),
        "trackingError": _finite_or_none(te_ann),
        "informationRatio": _finite_or_none(info_ratio),
        "series": series,
    }


def asset_class_breakdown(risk_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate capital weight, INR value, and volatility risk share by verified NSE asset class."""
    grouped: dict[str, dict[str, float]] = {}
    for row in risk_rows:
        cls = str(row.get("assetClass") or "Equity")
        bucket = grouped.setdefault(cls, {"weight": 0.0, "amountInr": 0.0, "shareOfRisk": 0.0, "count": 0.0})
        bucket["weight"] += float(row.get("weight") or 0.0)
        bucket["amountInr"] += float(row.get("amountInr") or 0.0)
        bucket["shareOfRisk"] += float(row.get("shareOfRisk") or 0.0)
        bucket["count"] += 1.0
    out = [
        {
            "assetClass": cls,
            "count": int(vals["count"]),
            "weight": _finite_or_none(vals["weight"]),
            "amountInr": _finite_or_none(vals["amountInr"]),
            "shareOfRisk": _finite_or_none(vals["shareOfRisk"]),
        }
        for cls, vals in grouped.items()
    ]
    out.sort(key=lambda r: float(r["weight"] or 0.0), reverse=True)
    return out


def risk_takeaways(
    risk_rows: list[dict[str, Any]],
    concentration: dict[str, Any],
    benchmark: dict[str, Any] | None = None,
) -> list[str]:
    """Generate concise, deterministic explanations strictly from computed portfolio metrics."""
    notes: list[str] = []
    if not risk_rows:
        return notes

    if len(risk_rows) == 1:
        only = risk_rows[0]
        notes.append(
            f"{only['name']} represents 100% of both capital and portfolio volatility (no diversification effect)."
        )
        return notes

    largest_risk = max(risk_rows, key=lambda r: float(r.get("shareOfRisk") or 0.0))
    gap = float(largest_risk["shareOfRisk"] or 0.0) - float(largest_risk["weight"] or 0.0)
    if abs(gap) >= 0.03:
        direction = "more" if gap > 0 else "less"
        notes.append(
            f"{largest_risk['name']} accounts for {largest_risk['shareOfRisk']*100:.1f}% of portfolio volatility "
            f"from {largest_risk['weight']*100:.1f}% of capital ({abs(gap)*100:.1f} pp {direction} than its money weight)."
        )
    else:
        notes.append(
            f"{largest_risk['name']} is the largest risk driver at {largest_risk['shareOfRisk']*100:.1f}% of volatility, "
            f"broadly aligned with its {largest_risk['weight']*100:.1f}% capital weight."
        )

    # Identify strongest diversifier (smallest risk share minus capital weight).
    diversifier = min(risk_rows, key=lambda r: float(r.get("shareOfRisk") or 0.0) - float(r.get("weight") or 0.0))
    div_gap = float(diversifier["weight"] or 0.0) - float(diversifier["shareOfRisk"] or 0.0)
    if div_gap >= 0.04:
        notes.append(
            f"{diversifier['name']} acts as a diversifier: {diversifier['weight']*100:.1f}% of capital generates only "
            f"{diversifier['shareOfRisk']*100:.1f}% of portfolio volatility."
        )

    hhi = float(concentration.get("hhiWeight") or 0.0)
    eff_n = concentration.get("effectiveNWeight")
    top3 = float(concentration.get("top3Weight") or 0.0)
    eff_text = f" (effective N = {eff_n:.1f})" if eff_n else ""
    conc_word = {"Diversified": "low", "Moderate": "moderate", "Concentrated": "high"}.get(
        str(concentration.get("label", "Moderate")), "moderate"
    )
    notes.append(
        f"Concentration is {conc_word}: HHI = {hhi:.2f}{eff_text}, "
        f"with the top 3 holdings representing {top3*100:.1f}% of invested capital."
    )

    if benchmark and benchmark.get("beta") is not None and benchmark.get("trackingError") is not None:
        beta = float(benchmark["beta"])
        te = float(benchmark["trackingError"])
        stance = "more sensitive" if beta > 1.05 else ("less sensitive" if beta < 0.95 else "similarly sensitive")
        notes.append(
            f"Vs. {benchmark['ticker']} proxy: beta = {beta:.2f} ({stance} to market swings) with "
            f"{te*100:.1f}% annualised tracking error over {benchmark['matchedDays']:,} matched days."
        )
    return notes


def custom_stress_shock(
    weights: dict[str, float],
    names: dict[str, str],
    asset_classes: dict[str, str],
    portfolio_value_inr: float,
    *,
    class_shocks: dict[str, float] | None = None,
    ticker_shocks: dict[str, float] | None = None,
    scenario_name: str = "Custom stress scenario",
) -> dict[str, Any]:
    """Deterministic one-step user-defined shock: asset-class defaults overridden by per-ticker shocks."""
    if portfolio_value_inr <= 0 or not math.isfinite(portfolio_value_inr):
        raise ValueError("Portfolio value must be positive and finite.")
    cls_map = class_shocks or {}
    tk_map = ticker_shocks or {}

    rows = []
    total_return = 0.0
    for ticker, weight in weights.items():
        cls = asset_classes.get(ticker, "Equity")
        if ticker in tk_map:
            shock = float(tk_map[ticker])
            source = "asset override"
        elif cls in cls_map:
            shock = float(cls_map[cls])
            source = f"{cls} shock"
        else:
            shock = 0.0
            source = "default (0%)"
        if not math.isfinite(shock) or shock < -1.0 or shock > 1.0:
            raise ValueError(f"Shock for {names.get(ticker, ticker)} must be between -100% and +100%.")
        contribution = float(weight) * shock
        total_return += contribution
        rows.append({
            "ticker": ticker,
            "symbol": ticker.removesuffix(".NS"),
            "name": names.get(ticker, ticker),
            "assetClass": cls,
            "weight": _finite_or_none(weight),
            "shock": _finite_or_none(shock),
            "shockSource": source,
            "contribution": _finite_or_none(contribution),
            "impactInr": _finite_or_none(contribution * portfolio_value_inr),
        })

    rows.sort(key=lambda r: float(r["impactInr"] or 0.0))
    return {
        "scenario": scenario_name.strip() or "Custom stress scenario",
        "disclaimer": (
            "USER-DEFINED HYPOTHETICAL ASSUMPTION — deterministic one-step price shock with no probability attached. "
            "Not a forecast of future market losses."
        ),
        "portfolioValueInr": _finite_or_none(portfolio_value_inr),
        "portfolioReturn": _finite_or_none(total_return),
        "portfolioInr": _finite_or_none(total_return * portfolio_value_inr),
        "holdings": rows,
    }


def _single_summary(
    prices: pd.DataFrame,
    weights: dict[str, float],
    portfolio_value: float,
    risk_free_rate: float,
    names: dict[str, str],
    benchmark_prices: pd.Series | None,
) -> tuple[dict[str, Any], pd.Series]:
    port = analytics.analyse_portfolio(prices, weights, config.TRADING_DAYS_PER_YEAR)
    p_rets = port.returns["Portfolio"]
    p_wealth = port.wealth["Portfolio"]
    perf = port.performance.loc["Portfolio"]
    ra = analytics.risk_adjusted_metrics(p_rets, p_wealth, config.TRADING_DAYS_PER_YEAR, risk_free_rate)

    est = risk_models.estimate_risk(p_rets, (252,), (0.99, 0.95), config.EWMA_LAMBDA)
    hist_99 = est.latest.query("model == 'Historical' and confidence == 0.99").iloc[0]
    hist_95 = est.latest.query("model == 'Historical' and confidence == 0.95").iloc[0]
    fhs_99 = est.latest.query("model == 'FHS' and confidence == 0.99").iloc[0]

    w_vals = [float(v) for v in weights.values()]
    hhi = sum(w * w for w in w_vals)
    eff_n = 1.0 / hhi if hhi > 0 else float("nan")
    largest_risk_tk = port.risk["share_of_risk"].idxmax()

    bench = benchmark_metrics(p_rets, benchmark_prices) if benchmark_prices is not None else None
    summary = {
        "holdingCount": int(len(weights)),
        "portfolioValueInr": _finite_or_none(portfolio_value),
        "totalReturn": _finite_or_none(perf["total_return"]),
        "annualisedReturn": _finite_or_none(perf["annualised_return"]),
        "annualisedVolatility": _finite_or_none(perf["annualised_volatility"]),
        "maxDrawdown": _finite_or_none(perf["max_drawdown"]),
        "sharpe": _finite_or_none(ra["sharpe"]),
        "sortino": _finite_or_none(ra["sortino"]),
        "calmar": _finite_or_none(ra["calmar"]),
        "var99": _finite_or_none(hist_99["var"]),
        "var99Inr": _finite_or_none(float(hist_99["var"]) * portfolio_value),
        "es99": _finite_or_none(hist_99["es"]),
        "es99Inr": _finite_or_none(float(hist_99["es"]) * portfolio_value),
        "var95": _finite_or_none(hist_95["var"]),
        "var95Inr": _finite_or_none(float(hist_95["var"]) * portfolio_value),
        "es95": _finite_or_none(hist_95["es"]),
        "es95Inr": _finite_or_none(float(hist_95["es"]) * portfolio_value),
        "var99Fhs": _finite_or_none(fhs_99["var"]),
        "var99FhsInr": _finite_or_none(float(fhs_99["var"]) * portfolio_value),
        "hhiWeight": _finite_or_none(hhi),
        "effectiveNWeight": _finite_or_none(eff_n),
        "largestRiskContributor": names.get(largest_risk_tk, largest_risk_tk.removesuffix(".NS")),
        "largestRiskShare": _finite_or_none(port.risk.loc[largest_risk_tk, "share_of_risk"]),
        "beta": bench["beta"] if bench else None,
        "trackingError": bench["trackingError"] if bench else None,
    }
    return summary, p_rets


def compare_portfolios(
    prices_a: pd.DataFrame,
    weights_a: dict[str, float],
    prices_b: pd.DataFrame,
    weights_b: dict[str, float],
    *,
    portfolio_value_inr: float,
    risk_free_rate: float,
    names: dict[str, str],
    benchmark_prices: pd.Series | None = None,
    label_a: str = "Portfolio A (Active)",
    label_b: str = "Portfolio B (Alternative)",
) -> dict[str, Any]:
    """Compare Portfolio A and Portfolio B on EXACTLY aligned common trading dates & identical value."""
    common_dates = prices_a.index.intersection(prices_b.index).sort_values()
    if len(common_dates) - 1 < 252:
        raise ValueError(
            f"Only {max(len(common_dates) - 1, 0)} shared trading returns exist between Portfolio A and Portfolio B; "
            "at least 252 are required for an aligned comparison."
        )
    pa = prices_a.loc[common_dates]
    pb = prices_b.loc[common_dates]
    bench_aligned = benchmark_prices.reindex(common_dates).dropna() if benchmark_prices is not None else None

    sum_a, rets_a = _single_summary(pa, weights_a, portfolio_value_inr, risk_free_rate, names, bench_aligned)
    sum_b, rets_b = _single_summary(pb, weights_b, portfolio_value_inr, risk_free_rate, names, bench_aligned)

    numeric_keys = [
        "annualisedReturn", "annualisedVolatility", "maxDrawdown", "sharpe", "sortino", "calmar",
        "var99", "var99Inr", "es99", "es99Inr", "var95", "var95Inr", "var99Fhs", "var99FhsInr",
        "hhiWeight", "effectiveNWeight", "beta", "trackingError",
    ]
    delta = {
        k: _finite_or_none(sum_b[k] - sum_a[k]) if (sum_a[k] is not None and sum_b[k] is not None) else None
        for k in numeric_keys
    }

    # Aligned cumulative growth of 100
    wa = analytics.wealth_index(rets_a, common_dates[0])
    wb = analytics.wealth_index(rets_b, common_dates[0])
    w_bench = None
    if bench_aligned is not None and len(bench_aligned) == len(common_dates):
        w_bench = analytics.wealth_index(bench_aligned.pct_change().iloc[1:], common_dates[0])
    step = max(1, len(common_dates) // 450)
    keep = sorted(set(list(range(0, len(common_dates), step)) + [len(common_dates) - 1]))
    series = []
    for i in keep:
        pt: dict[str, Any] = {
            "date": common_dates[i].strftime("%Y-%m-%d"),
            "portfolioA": round(float(wa.iloc[i]), 3),
            "portfolioB": round(float(wb.iloc[i]), 3),
        }
        if w_bench is not None:
            pt["benchmark"] = round(float(w_bench.iloc[i]), 3)
        series.append(pt)

    # Rule-based Risk Intelligence (strictly derived from computed deltas, no advice/predictions).
    insights: list[str] = []
    d_vol = delta["annualisedVolatility"]
    if d_vol is not None and abs(d_vol) >= 0.002:
        verb = "reduces" if d_vol < 0 else "increases"
        insights.append(
            f"Switching to {label_b} {verb} historical annualised volatility by {abs(d_vol)*100:.2f} pp "
            f"({sum_a['annualisedVolatility']*100:.2f}% → {sum_b['annualisedVolatility']*100:.2f}%)."
        )
    d_var = delta["var99Inr"]
    if d_var is not None and abs(d_var) >= 1.0:
        verb = "lowers" if d_var < 0 else "raises"
        insights.append(
            f"99% 1-day Historical VaR {verb} by INR {abs(d_var):,.0f} "
            f"(INR {sum_a['var99Inr']:,.0f} → INR {sum_b['var99Inr']:,.0f}) on INR {portfolio_value_inr:,.0f}."
        )
    d_mdd = delta["maxDrawdown"]
    if d_mdd is not None and abs(d_mdd) >= 0.005:
        verb = "shallower" if d_mdd > 0 else "deeper"
        insights.append(
            f"Historical maximum drawdown is {abs(d_mdd)*100:.2f} pp {verb} "
            f"({sum_a['maxDrawdown']*100:.1f}% → {sum_b['maxDrawdown']*100:.1f}%)."
        )
    d_hhi = delta["hhiWeight"]
    if d_hhi is not None and abs(d_hhi) >= 0.02:
        verb = "less concentrated" if d_hhi < 0 else "more concentrated"
        insights.append(
            f"Capital allocation becomes {verb}: HHI {sum_a['hhiWeight']:.2f} → {sum_b['hhiWeight']:.2f} "
            f"(effective N {sum_a['effectiveNWeight']:.1f} → {sum_b['effectiveNWeight']:.1f})."
        )
    d_ret = delta["annualisedReturn"]
    if d_ret is not None:
        insights.append(
            f"Historical annualised return differs by {d_ret*100:+.2f} pp "
            f"({sum_a['annualisedReturn']*100:.2f}% vs. {sum_b['annualisedReturn']*100:.2f}%) — descriptive past data, not a forecast."
        )

    return {
        "labelA": label_a,
        "labelB": label_b,
        "startDate": common_dates[0].strftime("%Y-%m-%d"),
        "endDate": common_dates[-1].strftime("%Y-%m-%d"),
        "matchedDays": int(len(common_dates) - 1),
        "portfolioValueInr": _finite_or_none(portfolio_value_inr),
        "riskFreeRate": _finite_or_none(risk_free_rate),
        "portfolioA": sum_a,
        "portfolioB": sum_b,
        "deltaBMinusA": delta,
        "series": series,
        "insights": insights,
        "holdingsA": [
            {"ticker": t, "symbol": t.removesuffix(".NS"), "name": names.get(t, t), "weight": _finite_or_none(w)}
            for t, w in weights_a.items()
        ],
        "holdingsB": [
            {"ticker": t, "symbol": t.removesuffix(".NS"), "name": names.get(t, t), "weight": _finite_or_none(w)}
            for t, w in weights_b.items()
        ],
    }


def comparison_to_csv(comparison: dict[str, Any]) -> str:
    """Export aligned Portfolio A vs B comparison metrics to CSV."""
    labels = [
        ("holdingCount", "Holdings count"),
        ("portfolioValueInr", "Portfolio value (INR)"),
        ("annualisedReturn", "Annualised return (decimal)"),
        ("annualisedVolatility", "Annualised volatility (decimal)"),
        ("maxDrawdown", "Max drawdown (decimal)"),
        ("sharpe", "Sharpe ratio"),
        ("sortino", "Sortino ratio"),
        ("calmar", "Calmar ratio"),
        ("var99", "99% 1d Historical VaR (decimal)"),
        ("var99Inr", "99% 1d Historical VaR (INR)"),
        ("es99", "99% 1d Historical ES (decimal)"),
        ("es99Inr", "99% 1d Historical ES (INR)"),
        ("var95", "95% 1d Historical VaR (decimal)"),
        ("var95Inr", "95% 1d Historical VaR (INR)"),
        ("var99Fhs", "99% 1d FHS VaR (decimal)"),
        ("hhiWeight", "Concentration HHI"),
        ("effectiveNWeight", "Effective N"),
        ("beta", "Beta vs NIFTYBEES proxy"),
        ("trackingError", "Annualised tracking error (decimal)"),
    ]
    a = comparison["portfolioA"]
    b = comparison["portfolioB"]
    d = comparison["deltaBMinusA"]
    rows = [
        {
            "metric": title,
            "portfolio_a": a.get(key),
            "portfolio_b": b.get(key),
            "delta_b_minus_a": d.get(key),
            "start_date": comparison["startDate"],
            "end_date": comparison["endDate"],
        }
        for key, title in labels
    ]
    return pd.DataFrame(rows).to_csv(index=False)
