"""JSON-safe serializers converting pure risklens results into API payloads."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from risklens import analytics, backtesting, config, dashboard_report, decision_tools, portfolio_report, risk_models, stress_report
from risklens.backtest_report import BacktestAnalysis
from risklens.custom_data import PreparedData
from risklens.dashboard import LiveResults


def clean_scalar(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (pd.Timestamp,)):
        return None if pd.isna(value) else value.strftime("%Y-%m-%d")
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return None if not math.isfinite(v) else v
    if pd.isna(value):
        return None
    return value


def frame_records(frame: pd.DataFrame, *, include_index: str | None = None) -> list[dict[str, Any]]:
    df = frame.copy()
    if include_index is not None:
        df = df.reset_index().rename(columns={"index": include_index, df.index.name or "index": include_index})
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append({str(k): clean_scalar(v) for k, v in row.items()})
    return records


def build_histogram(returns: pd.Series, bins: int = 44) -> list[dict[str, Any]]:
    arr = returns.to_numpy(dtype=float)
    arr = arr[np.isfinite(arr)]
    counts, edges = np.histogram(arr, bins=bins)
    mean, std = float(arr.mean()), float(arr.std(ddof=1))
    width = float(edges[1] - edges[0])
    total = float(len(arr))
    out: list[dict[str, Any]] = []
    for i, count in enumerate(counts):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mid = 0.5 * (lo + hi)
        pdf = (1.0 / (std * math.sqrt(2.0 * math.pi))) * math.exp(-0.5 * ((mid - mean) / std) ** 2) if std > 0 else 0.0
        expected = pdf * total * width
        out.append({
            "binStart": clean_scalar(lo),
            "binEnd": clean_scalar(hi),
            "midPct": round(mid * 100.0, 3),
            "actual": int(count),
            "normalExpected": round(expected, 2),
        })
    return out


def _concentration_metrics(risk_rows: list[dict[str, Any]]) -> dict[str, Any]:
    weights = sorted((float(r["weight"] or 0.0) for r in risk_rows), reverse=True)
    shares = [float(r["shareOfRisk"] or 0.0) for r in risk_rows]
    hhi_w = sum(w * w for w in weights)
    hhi_r = sum(s * s for s in shares)
    label = "Diversified" if hhi_w < 0.15 else ("Moderate" if hhi_w < 0.25 else "Concentrated")
    return {
        "hhiWeight": clean_scalar(hhi_w),
        "effectiveNWeight": clean_scalar(1.0 / hhi_w if hhi_w > 0 else None),
        "hhiRisk": clean_scalar(hhi_r),
        "effectiveNRisk": clean_scalar(1.0 / hhi_r if hhi_r > 0 else None),
        "top1Weight": clean_scalar(weights[0] if weights else 0.0),
        "top3Weight": clean_scalar(sum(weights[:3])),
        "top5Weight": clean_scalar(sum(weights[:5])),
        "top10Weight": clean_scalar(sum(weights[:10])),
        "label": label,
    }


def serialize_portfolio(
    results: LiveResults,
    *,
    version_id: str,
    data_through: str,
    provider: str,
    risk_free_rate: float,
    cost_bps: float,
    mode: str = "percent",
    amounts: dict[str, float] | None = None,
    warnings: list[str] | None = None,
    prepared: PreparedData | None = None,
    benchmark_prices: pd.Series | None = None,
) -> dict[str, Any]:
    names = results.names
    portfolio = results.portfolio
    risk = results.risk
    prices = portfolio.wealth  # base 100, exact index match

    # Stage 2 performance & risk-adjusted metrics
    perf_rows = []
    for key, row in portfolio.performance.iterrows():
        perf_rows.append({
            "ticker": key,
            "name": "Portfolio" if key == "Portfolio" else names.get(key, key),
            "isPortfolio": key == "Portfolio",
            "totalReturn": clean_scalar(row["total_return"]),
            "annualisedReturn": clean_scalar(row["annualised_return"]),
            "annualisedVolatility": clean_scalar(row["annualised_volatility"]),
            "maxDrawdown": clean_scalar(row["max_drawdown"]),
            "drawdownPeak": clean_scalar(row["drawdown_peak"]),
            "drawdownTrough": clean_scalar(row["drawdown_trough"]),
            "drawdownRecovery": clean_scalar(row["drawdown_recovery"]),
            "bestDay": clean_scalar(row["best_day"]),
            "worstDay": clean_scalar(row["worst_day"]),
        })

    risk_adjusted = analytics.risk_adjusted_metrics(
        portfolio.returns["Portfolio"],
        portfolio.wealth["Portfolio"],
        config.TRADING_DAYS_PER_YEAR,
        risk_free_rate,
    )

    # Buy-and-hold vs daily rebalancing comparison using exact price ratios rebuilt from wealth/returns.
    # Reconstruct normalised close matrix anchored at 100 so buy_and_hold_comparison runs identically.
    asset_wealth = portfolio.wealth.drop(columns="Portfolio")
    bh_wealth, bh_summary = analytics.buy_and_hold_comparison(
        asset_wealth, results.weights, config.TRADING_DAYS_PER_YEAR, cost_bps=cost_bps
    )
    dd_series = analytics.drawdowns(portfolio.wealth["Portfolio"])

    # Time series (wealth, drawdown, rebalancing vs buy-and-hold)
    # Keep full calculation across all holdings & dates; limit chart series columns/points so 100+ holdings stay <4.5MB.
    top_chart_tickers = sorted(results.weights, key=lambda t: results.weights[t], reverse=True)[:6]
    idx_all = list(range(len(portfolio.wealth.index)))
    if len(idx_all) > 750 and len(results.weights) > 8:
        stride = max(1, len(idx_all) // 600)
        keep_pos = sorted(set(idx_all[::stride] + [idx_all[-1]]))
    else:
        keep_pos = idx_all

    wealth_series = []
    for pos in keep_pos:
        dt = portfolio.wealth.index[pos]
        point: dict[str, Any] = {
            "date": dt.strftime("%Y-%m-%d"),
            "Portfolio": round(float(portfolio.wealth.loc[dt, "Portfolio"]), 3),
            "drawdown": round(float(dd_series.loc[dt]), 5),
            "rebalanced": round(float(bh_wealth.iloc[:, 0].loc[dt]), 3),
            "buyAndHold": round(float(bh_wealth.iloc[:, 1].loc[dt]), 3),
        }
        for col in top_chart_tickers:
            point[col] = round(float(portfolio.wealth.loc[dt, col]), 3)
        wealth_series.append(point)

    # Risk contributions
    risk_rows = []
    for ticker, row in portfolio.risk.iterrows():
        w = float(row["weight"])
        risk_rows.append({
            "ticker": ticker,
            "name": names.get(ticker, ticker),
            "assetClass": results.classes.get(ticker, "Equity"),
            "weight": clean_scalar(w),
            "amountInr": clean_scalar(amounts[ticker] if amounts and ticker in amounts else w * results.portfolio_value),
            "volatility": clean_scalar(row["volatility"]),
            "marginalContribution": clean_scalar(row["marginal_contribution"]),
            "riskContribution": clean_scalar(row["risk_contribution"]),
            "shareOfRisk": clean_scalar(row["share_of_risk"]),
        })

    # Correlation & covariance matrices (visual grid capped at Top 15 by weight for 100+ holdings readability & payload size)
    all_corr_tickers = list(portfolio.correlation.columns)
    max_matrix_assets = 15
    if len(all_corr_tickers) > max_matrix_assets:
        display_tickers = sorted(all_corr_tickers, key=lambda t: results.weights[t], reverse=True)[:max_matrix_assets]
        matrix_truncated = True
    else:
        display_tickers = all_corr_tickers
        matrix_truncated = False
    corr_sub = portfolio.correlation.loc[display_tickers, display_tickers]
    cov_sub = portfolio.covariance.loc[display_tickers, display_tickers]
    corr_matrix = [
        [clean_scalar(corr_sub.iloc[i, j]) for j in range(len(display_tickers))]
        for i in range(len(display_tickers))
    ]
    cov_matrix = [
        [clean_scalar(cov_sub.iloc[i, j]) for j in range(len(display_tickers))]
        for i in range(len(display_tickers))
    ]

    # Stage 3 rolling risk (pivot compactly by date/window/confidence for snappy Recharts rendering)
    rolling_grouped: dict[str, list[dict[str, Any]]] = {}
    for (window, conf), sub in risk.rolling.groupby(["window", "confidence"], sort=False):
        key = f"{int(window)}_{int(round(float(conf) * 100))}"
        by_date: dict[str, dict[str, Any]] = {}
        for row in sub.itertuples():
            dt_str = row.date.strftime("%Y-%m-%d")
            entry = by_date.setdefault(dt_str, {"date": dt_str})
            entry[f"{row.model}_var"] = clean_scalar(round(float(row.var), 6))
            entry[f"{row.model}_es"] = clean_scalar(round(float(row.es), 6))
        rolling_grouped[key] = list(by_date.values())

    # Stage 4 crisis paths (value of 100 during each crisis)
    asset_returns = portfolio.returns.drop(columns="Portfolio")
    crisis_paths: dict[str, list[dict[str, Any]]] = {}
    for c_row in results.crises.itertuples():
        part = asset_returns[(asset_returns.index > c_row.start) & (asset_returns.index <= c_row.end)]
        port_ret = part @ portfolio.weights
        val = (1 + port_ret).cumprod() * 100.0
        pts = [{"date": c_row.start.strftime("%Y-%m-%d"), "value": 100.0}]
        pts.extend({"date": dt.strftime("%Y-%m-%d"), "value": round(float(v), 2)} for dt, v in val.items())
        crisis_paths[str(c_row.crisis)] = pts

    # Stage 4 crisis contributions (exact top 10 when > 12 holdings to keep payload compact)
    crisis_contrib = []
    top_detail_tickers = sorted(results.weights, key=lambda t: results.weights[t], reverse=True)[:10]
    for crisis_name, row in results.crisis_contributions.iterrows():
        entry: dict[str, Any] = {"crisis": str(crisis_name)}
        cols = top_detail_tickers if len(results.weights) > 12 else list(row.index)
        for col in cols:
            entry[names.get(col, col)] = clean_scalar(row[col])
        crisis_contrib.append(entry)

    # Stage 4 hypothetical scenarios
    scenario_rows = []
    for scen_name, row in results.scenarios.iterrows():
        cols = top_detail_tickers if len(results.weights) > 12 else [c for c in row.index if c != "Portfolio"]
        contribs = {
            names.get(col, col): clean_scalar(row[col])
            for col in cols
        }
        assumptions = {
            names.get(col, col): clean_scalar(results.shocks[scen_name][col])
            for col in cols
        }
        scenario_rows.append({
            "scenario": str(scen_name),
            "portfolioReturn": clean_scalar(row["Portfolio"]),
            "portfolioInr": clean_scalar(float(row["Portfolio"]) * results.portfolio_value),
            "contributions": contribs,
            "assumptions": assumptions,
            "truncated": len(results.weights) > 12,
        })

    # Regime correlations (capped at top 15 by weight)
    regime_corrs = {
        regime: {
            "labels": [names.get(t, t) for t in display_tickers],
            "matrix": [
                [clean_scalar(mat.loc[display_tickers[i], display_tickers[j]]) for j in range(len(display_tickers))]
                for i in range(len(display_tickers))
            ],
        }
        for regime, mat in results.correlations.items()
    }

    is_default = (
        set(results.weights) == set(config.TICKERS)
        and all(abs(results.weights[t] - config.WEIGHTS[t]) < 1e-6 for t in config.TICKERS)
    )

    concentration = _concentration_metrics(risk_rows)
    class_breakdown = decision_tools.asset_class_breakdown(risk_rows)
    bench = (
        decision_tools.benchmark_metrics(portfolio.returns["Portfolio"], benchmark_prices)
        if benchmark_prices is not None
        else None
    )
    takeaways = decision_tools.risk_takeaways(risk_rows, concentration, bench)
    largest_risk = max(risk_rows, key=lambda r: r["shareOfRisk"] or 0.0)
    headline_window, headline_conf = config.VAR_WINDOWS[0], config.CONFIDENCE_LEVELS[0]
    headline_hist = results.next_day("Historical", headline_window, headline_conf)
    headline_fhs = results.next_day("FHS", headline_window, headline_conf)
    hist_95 = results.next_day("Historical", headline_window, 0.95)
    fhs_95 = results.next_day("FHS", headline_window, 0.95)
    all_warnings = list(warnings or [])
    if len(results.weights) == 1:
        all_warnings.append("Single-stock portfolio: no diversification benefit; pairwise correlations are not applicable.")
    if len(results.weights) > 25:
        all_warnings.append(
            f"Large portfolio ({len(results.weights)} holdings): charts show top holdings for readability while all "
            f"{len(results.weights)} holdings are included in every risk/return calculation and export."
        )
    if matrix_truncated:
        all_warnings.append(
            f"Correlation/covariance heatmap displays the top {max_matrix_assets} holdings by weight. Full matrix is in the ZIP export."
        )

    return {
        "meta": {
            "versionId": version_id,
            "dataThrough": data_through,
            "firstDate": portfolio.wealth.index[0].strftime("%Y-%m-%d"),
            "tradingDays": int(len(portfolio.returns)),
            "provider": provider,
            "isDefaultPortfolio": is_default,
            "mode": mode,
            "holdingCount": int(len(results.weights)),
            "portfolioValueInr": float(results.portfolio_value),
            "riskFreeRate": float(risk_free_rate),
            "costBps": float(cost_bps),
            "ewmaLambda": float(config.EWMA_LAMBDA),
            "models": list(risk_models.MODELS),
            "windows": [int(w) for w in config.VAR_WINDOWS],
            "confidenceLevels": [float(c) for c in config.CONFIDENCE_LEVELS],
            "topChartTickers": top_chart_tickers,
            "warnings": all_warnings,
            "dataNotes": dashboard_report.data_notes(prepared),
            "dataQualitySummary": frame_records(prepared.summary) if prepared is not None else [],
            "customAssetLog": frame_records(prepared.log) if prepared is not None and not prepared.log.empty else [],
        },
        "holdings": [
            {
                "ticker": t,
                "symbol": t.removesuffix(".NS"),
                "name": names.get(t, t),
                "assetClass": results.classes.get(t, "Equity"),
                "weight": clean_scalar(w),
                "amountInr": clean_scalar(amounts[t] if amounts and t in amounts else w * results.portfolio_value),
                "shareOfRisk": clean_scalar(portfolio.risk.loc[t, "share_of_risk"]),
            }
            for t, w in results.weights.items()
        ],
        "concentration": concentration,
        "assetClassBreakdown": class_breakdown,
        "benchmark": bench,
        "takeaways": takeaways,
        "headline": {
            "annualisedReturn": perf_rows[0]["annualisedReturn"],
            "totalReturn": perf_rows[0]["totalReturn"],
            "annualisedVolatility": perf_rows[0]["annualisedVolatility"],
            "maxDrawdown": perf_rows[0]["maxDrawdown"],
            "drawdownPeak": perf_rows[0]["drawdownPeak"],
            "drawdownTrough": perf_rows[0]["drawdownTrough"],
            "drawdownRecovery": perf_rows[0]["drawdownRecovery"],
            "var99Historical": clean_scalar(headline_hist["var"]),
            "var99HistoricalInr": clean_scalar(headline_hist["var_inr"]),
            "es99Historical": clean_scalar(headline_hist["es"]),
            "es99HistoricalInr": clean_scalar(headline_hist["es_inr"]),
            "var95Historical": clean_scalar(hist_95["var"]),
            "var95HistoricalInr": clean_scalar(hist_95["var_inr"]),
            "es95Historical": clean_scalar(hist_95["es"]),
            "es95HistoricalInr": clean_scalar(hist_95["es_inr"]),
            "var99Fhs": clean_scalar(headline_fhs["var"]),
            "var99FhsInr": clean_scalar(headline_fhs["var_inr"]),
            "es99Fhs": clean_scalar(headline_fhs["es"]),
            "es99FhsInr": clean_scalar(headline_fhs["es_inr"]),
            "var95Fhs": clean_scalar(fhs_95["var"]),
            "var95FhsInr": clean_scalar(fhs_95["var_inr"]),
            "es95Fhs": clean_scalar(fhs_95["es"]),
            "es95FhsInr": clean_scalar(fhs_95["es_inr"]),
            "largestRiskContributor": largest_risk["name"],
            "largestRiskShare": largest_risk["shareOfRisk"],
            "sharpe": clean_scalar(risk_adjusted["sharpe"]),
            "sortino": clean_scalar(risk_adjusted["sortino"]),
            "calmar": clean_scalar(risk_adjusted["calmar"]),
        },
        "performance": perf_rows,
        "riskContributions": risk_rows,
        "buyAndHoldSummary": frame_records(bh_summary),
        "wealthSeries": wealth_series,
        "correlation": {
            "tickers": display_tickers,
            "labels": [names.get(t, t) for t in display_tickers],
            "matrix": corr_matrix,
            "isTruncated": matrix_truncated,
            "fullCount": len(all_corr_tickers),
        },
        "covariance": {
            "tickers": display_tickers,
            "labels": [names.get(t, t) for t in display_tickers],
            "matrix": cov_matrix,
            "isTruncated": matrix_truncated,
            "fullCount": len(all_corr_tickers),
        },
        "risk": {
            "latest": frame_records(risk.latest),
            "windowComparison": frame_records(risk.window_comparison),
            "uncertainty": frame_records(risk.uncertainty),
            "shape": frame_records(risk.shape),
            "histogram": build_histogram(portfolio.returns["Portfolio"]),
            "rolling": rolling_grouped,
        },
        "stress": {
            "crises": frame_records(results.crises),
            "crisisContributions": crisis_contrib,
            "crisisPaths": crisis_paths,
            "scenarios": scenario_rows,
            "regimes": frame_records(results.regimes),
            "regimeThreshold": clean_scalar(results.threshold),
            "regimeCorrelations": regime_corrs,
        },
        "disclosures": {
            "assumptions": dashboard_report.assumptions(results),
            "limitations": dashboard_report.limitations(results),
            "notBacktested": dashboard_report.NOT_BACKTESTED,
            "generalLimitations": list(portfolio_report.GENERAL_LIMITATIONS),
            "scenarioLimitations": list(stress_report.SCENARIO_AND_CRISIS_LIMITATIONS),
        },
    }


def serialize_backtest(
    analysis: BacktestAnalysis,
    *,
    label: str,
    is_baseline: bool,
    names: dict[str, str],
    portfolio_value: float,
) -> dict[str, Any]:
    window = analysis.window
    basel = backtesting.basel_traffic_light(analysis.aligned, window, confidence=0.99, days=250)
    es_bt = backtesting.es_backtest(analysis.aligned)

    # Timeline series for exception charts (headline window, both confidence levels)
    timelines: dict[str, list[dict[str, Any]]] = {}
    for conf in config.CONFIDENCE_LEVELS:
        key = str(int(round(conf * 100)))
        sub = analysis.aligned[(analysis.aligned["window"] == window) & (analysis.aligned["confidence"] == conf)]
        by_date: dict[str, dict[str, Any]] = {}
        for row in sub.itertuples():
            dt_str = row.date.strftime("%Y-%m-%d")
            entry = by_date.setdefault(dt_str, {
                "date": dt_str,
                "loss": clean_scalar(round(float(row.loss), 6)),
            })
            entry[f"{row.model}_var"] = clean_scalar(round(float(row.var), 6))
            entry[f"{row.model}_exc"] = bool(row.exception)
        timelines[key] = list(by_date.values())

    yearly_map = {
        str(int(round(float(conf) * 100))): frame_records(df)
        for conf, df in analysis.yearly.items()
    }

    return {
        "label": label,
        "isBaseline": is_baseline,
        "window": int(window),
        "significance": float(analysis.significance),
        "weights": {
            names.get(t, t): clean_scalar(w)
            for t, w in analysis.weights.items()
        },
        "portfolioValueInr": float(portfolio_value),
        "results": frame_records(analysis.results),
        "basel": frame_records(basel) if not basel.empty else [],
        "esBacktest": frame_records(es_bt) if not es_bt.empty else [],
        "yearly": yearly_map,
        "power": frame_records(analysis.power),
        "timelines": timelines,
    }
