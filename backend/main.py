"""Stateless FastAPI service exposing the pure RiskLens quantitative engine.

All core market data, NSE symbol lists, cleaning logs, verified custom assets,
and computed portfolio caches live in Neon Postgres — zero CSV writes on Vercel.
No synthetic or fabricated market data is ever returned.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import sys
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import db
from backend.serializers import serialize_backtest, serialize_portfolio
from risklens import config, custom_data, dashboard, dashboard_report, decision_tools, frontier, pdf_report
from risklens.nse_data import NseUnavailable

app = FastAPI(
    title="RiskLens Quantitative Risk API",
    version="2.0.0",
    description="Stateless portfolio analytics, VaR/ES (Historical, Normal, EWMA, FHS), stress testing, and backtesting API for NSE equities & ETFs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


# Practical per-request bounds for stateless serverless computation (not an arbitrary 7-stock UI cap).
V2_MIN_ASSETS = 1
V2_MAX_ASSETS = 150


class PortfolioRequest(BaseModel):
    mode: Literal["percent", "amount"] = "percent"
    weights: dict[str, float] | None = Field(
        default=None,
        description="Percentage mode: mapping from NSE Yahoo ticker (e.g. 'HDFCBANK.NS') to percentage (0–100) summing to 100%.",
    )
    amounts: dict[str, float] | None = Field(
        default=None,
        description="Amount mode: mapping from NSE Yahoo ticker to rupee amount invested (>= 0, total > 0).",
    )
    portfolioValueInr: float | None = Field(
        default=None,
        gt=0,
        le=1e13,
        description="Optional portfolio value in INR for percentage mode (defaults to 10,00,000). Ignored in amount mode where total = sum(amounts).",
    )
    riskFreeRate: float = Field(default=config.DEFAULT_RISK_FREE_RATE, ge=-0.5, le=0.5)
    costBps: float = Field(default=0.0, ge=0.0, le=100.0)


def _canonical_cache_key(
    version_id: str,
    endpoint: str,
    weights: dict[str, float],
    portfolio_value: float,
    extra: dict[str, Any] | None = None,
) -> str:
    payload = {
        "v": version_id,
        "ep": endpoint,
        "w": {k: round(float(v), 8) for k, v in sorted(weights.items())},
        "pv": round(float(portfolio_value), 2),
        "x": extra or {},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _check_tickers(tickers: list[str]) -> None:
    if len(tickers) < V2_MIN_ASSETS:
        raise HTTPException(status_code=422, detail=f"Choose at least {V2_MIN_ASSETS} NSE asset.")
    if len(tickers) > V2_MAX_ASSETS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Portfolio has {len(tickers)} assets, exceeding the current per-request server capacity "
                f"({V2_MAX_ASSETS} holdings). Remove some holdings to analyse within serverless memory/time limits."
            ),
        )
    for t in tickers:
        if not t.endswith(".NS"):
            raise HTTPException(status_code=422, detail=f"Ticker '{t}' must end with '.NS' (NSE listing).")


def _resolve_portfolio_inputs(req: PortfolioRequest) -> tuple[dict[str, float], float, dict[str, float], str]:
    """Validate percent or amount inputs and return (weights, portfolio_value_inr, amounts_inr, mode)."""
    if req.mode == "amount":
        if not req.amounts:
            raise HTTPException(status_code=422, detail="Enter rupee investment amounts for at least 1 NSE asset.")
        tickers = list(req.amounts.keys())
        _check_tickers(tickers)
        names = dashboard.display_names(tickers)
        clean_amounts: dict[str, float] = {}
        for ticker, raw_val in req.amounts.items():
            if raw_val is None or not math.isfinite(float(raw_val)):
                raise HTTPException(
                    status_code=422,
                    detail=f"Enter a valid finite rupee amount for {names.get(ticker, ticker)}.",
                )
            val = float(raw_val)
            if val < 0:
                raise HTTPException(
                    status_code=422,
                    detail=f"Investment amount for {names.get(ticker, ticker)} cannot be negative.",
                )
            clean_amounts[ticker] = val
        total = sum(clean_amounts.values())
        if not math.isfinite(total) or total <= 0:
            raise HTTPException(
                status_code=422,
                detail="Total investment must be greater than INR 0.",
            )
        weights = {t: v / total for t, v in clean_amounts.items()}
        return weights, float(total), clean_amounts, "amount"

    raw_percentages = req.weights
    if not raw_percentages:
        raise HTTPException(status_code=422, detail="Provide at least 1 NSE ticker with percentage weights summing to 100%.")
    tickers = list(raw_percentages.keys())
    _check_tickers(tickers)
    names = dashboard.display_names(tickers)
    for ticker, raw_val in raw_percentages.items():
        if raw_val is None or not math.isfinite(float(raw_val)):
            raise HTTPException(
                status_code=422,
                detail=f"Enter a valid percentage for {names.get(ticker, ticker)}. Use 0 to leave it out.",
            )
    problem = dashboard.allocation_problem(
        raw_percentages, names, min_assets=V2_MIN_ASSETS, max_assets=V2_MAX_ASSETS
    )
    if problem is not None:
        raise HTTPException(status_code=422, detail=problem)
    weights = dashboard.to_weights(raw_percentages)
    pv = float(req.portfolioValueInr if req.portfolioValueInr is not None else config.PORTFOLIO_VALUE_INR)
    amounts = {t: w * pv for t, w in weights.items()}
    return weights, pv, amounts, "percent"


def _get_extreme_moves_registry() -> pd.DataFrame:
    """Prefer Neon Postgres audit table; fall back to version-controlled reference CSV."""
    rows = db.load_verified_extreme_moves()
    if rows:
        return pd.DataFrame(rows)
    return custom_data.load_verified_extreme_moves()


def _prepare_prices_from_db(
    version: dict[str, Any], tickers: list[str]
) -> tuple[pd.DataFrame, custom_data.PreparedData]:
    version_id = version["version_id"]
    core_prices = db.load_core_prices(version_id)
    symbol_map = db.get_symbol_info(tickers)
    extreme_registry: pd.DataFrame | None = None

    missing_symbols = [t for t in tickers if t not in core_prices.columns and t not in symbol_map]
    if missing_symbols:
        names = ", ".join(t.removesuffix(".NS") for t in missing_symbols)
        raise HTTPException(status_code=422, detail=f"Unsupported NSE symbol(s): {names}.")

    custom_needed = [t for t in tickers if t not in core_prices.columns]
    cached_custom = db.get_cached_custom_assets(version_id, custom_needed)

    assets: list[custom_data.AssetData] = []
    problems: list[str] = []
    stage1_repairs: dict[str, int] = {}
    for entry in db.load_cleaning_log(version_id):
        if entry.get("treatment") and "NSE close" in str(entry["treatment"]) and entry.get("ticker"):
            tk = str(entry["ticker"])
            stage1_repairs[tk] = stage1_repairs.get(tk, 0) + 1

    for ticker in tickers:
        if ticker in core_prices.columns:
            assets.append(custom_data.AssetData(ticker, core_prices[ticker], "Every date compared with NSE (Stage 1b)"))
            continue
        if ticker in cached_custom:
            cached = cached_custom[ticker]
            series = pd.Series(cached["series"], dtype=float)
            series.index = pd.to_datetime(series.index)
            series = series.sort_index()
            log_entries = cached.get("log") or []
            for item in log_entries:
                if "date" in item and isinstance(item["date"], str):
                    item["date"] = pd.Timestamp(item["date"])
            assets.append(custom_data.AssetData(ticker, series, cached["checked"], list(cached.get("warnings") or []), log_entries))
            continue

        # Attempt real Yahoo + NSE verification once; never fabricate data if blocked on cloud IP.
        try:
            history = custom_data.download_history(ticker, end=version["end_exclusive"].isoformat())
            asset, large = custom_data.check_asset(ticker, history, core_prices.index)
            if not large.empty:
                if extreme_registry is None:
                    extreme_registry = _get_extreme_moves_registry()
                verified_events, info_messages, blocking = custom_data.classify_large_moves(
                    ticker, large, extreme_registry
                )
                if blocking:
                    problems.extend(blocking)
                    continue
                asset.warnings.extend(info_messages)
                if verified_events:
                    asset.checked = "Automatic checks + verified tail events"
            db.save_custom_asset(version_id, ticker, asset.checked, asset.warnings, asset.log, asset.prices)
            assets.append(asset)
        except custom_data.DataBlocked as blocked:
            text = " ".join(blocked.problems)
            if "download failed" in text.lower() or "could not be reached" in text.lower() or "unavailable" in text.lower():
                raise HTTPException(
                    status_code=503,
                    detail=(
                        f"Live market data fetch for {ticker.removesuffix('.NS')} is currently unavailable on this server "
                        f"(Yahoo Finance/NSE may rate-limit cloud IPs). Core 5 assets and previously cached assets work normally. "
                        f"Details: {text}"
                    ),
                ) from blocked
            problems.extend(blocked.problems)
        except NseUnavailable as exc:
            raise HTTPException(status_code=503, detail=f"Official NSE verification unavailable: {exc}") from exc

    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))

    prices = pd.concat({a.ticker: a.prices for a in assets}, axis=1, sort=True).dropna().rename_axis("Date")
    if len(prices) - 1 < custom_data.MIN_RETURNS:
        youngest = max(assets, key=lambda a: a.prices.index[0])
        raise HTTPException(
            status_code=422,
            detail=(
                f"Only {max(len(prices) - 1, 0)} common daily returns are available, but {custom_data.MIN_RETURNS} are needed. "
                f"{youngest.ticker.removesuffix('.NS')} has the shortest history (from {youngest.prices.index[0]:%d %b %Y})."
            ),
        )

    def repaired_label(asset: custom_data.AssetData) -> str:
        if asset.ticker in core_prices.columns:
            return str(stage1_repairs.get(asset.ticker, 0))
        return str(sum("NSE close" in str(entry.get("treatment", "")) for entry in asset.log))

    summary = pd.DataFrame({
        "Asset": [a.ticker.removesuffix(".NS") for a in assets],
        "Data check": [a.checked for a in assets],
        "History from": [f"{a.prices.index[0]:%d %b %Y}" for a in assets],
        "Prices repaired from NSE": [repaired_label(a) for a in assets],
    })
    log_df = pd.DataFrame(
        [entry for a in assets for entry in a.log],
        columns=custom_data.LOG_COLUMNS,
    )
    prepared = custom_data.PreparedData(prices, summary, log_df, [w for a in assets for w in a.warnings])
    return prices, prepared


def _calculate_with_db_classes(
    prices: pd.DataFrame, weights: dict[str, float], portfolio_value: float
) -> dashboard.LiveResults:
    """Compute portfolio using pure risklens engine while reading asset classes from Postgres."""
    results = dashboard.calculate(prices, weights, portfolio_value=portfolio_value)
    info = db.get_symbol_info(list(prices.columns))
    for ticker, meta in info.items():
        results.classes[ticker] = meta["asset_class"]
    return results


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "risklens-api", "version": "2.0.0"}


@app.get("/api/v1/data/status")
def data_status() -> dict[str, Any]:
    try:
        version = db.get_active_version()
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    meta = version["metadata"] or {}
    return {
        "versionId": version["version_id"],
        "startDate": version["start_date"].isoformat(),
        "dataThrough": version["end_date"].isoformat(),
        "endExclusive": version["end_exclusive"].isoformat(),
        "provider": version["provider"],
        "rowCount": int(version["row_count"]),
        "changeCount": int(version["change_count"]),
        "sha256": version["sha256"],
        "tickers": meta.get("tickers", list(config.TICKERS)),
        "displayNames": meta.get("display_names", config.TICKERS),
        "defaultWeights": {k: round(v * 100.0, 2) for k, v in (meta.get("default_weights") or config.WEIGHTS).items()},
        "sourceNote": meta.get("source_note", "Yahoo Finance adjusted closes, verified against NSE bhavcopy files."),
        "minAssets": V2_MIN_ASSETS,
        "maxAssets": V2_MAX_ASSETS,
        "capacityNote": f"Supports 1 to {V2_MAX_ASSETS} NSE stocks/ETFs per analysis (system memory/timeout guard).",
        "portfolioValueInr": config.PORTFOLIO_VALUE_INR,
        "defaultRiskFreeRate": config.DEFAULT_RISK_FREE_RATE,
        "minReturns": custom_data.MIN_RETURNS,
        "rawDownloadedAt": meta.get("raw_downloaded_at"),
    }


@app.get("/api/v1/data/cleaning-log")
def cleaning_log() -> dict[str, Any]:
    try:
        version = db.get_active_version()
        rows = db.load_cleaning_log(version["version_id"])
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"versionId": version["version_id"], "count": len(rows), "entries": rows}


@app.get("/api/v1/data/verified-extreme-moves")
def verified_extreme_moves() -> dict[str, Any]:
    registry = _get_extreme_moves_registry()
    records = registry.to_dict(orient="records") if not registry.empty else []
    cleaned = [
        {k: (None if pd.isna(v) else v) for k, v in row.items()}
        for row in records
    ]
    return {"count": len(cleaned), "entries": cleaned}


@app.get("/api/v1/symbols")
def symbols(q: str = Query(default="", max_length=60), limit: int = Query(default=25, ge=1, le=100)) -> dict[str, Any]:
    try:
        rows = db.search_symbols(q, limit)
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"query": q, "count": len(rows), "symbols": rows}


def _load_benchmark_series(version_id: str) -> pd.Series | None:
    """Return cached NIFTYBEES.NS total-return ETF proxy from Neon Postgres if available."""
    cached = db.get_cached_custom_assets(version_id, ["NIFTYBEES.NS"]).get("NIFTYBEES.NS")
    if not cached or not cached.get("series"):
        return None
    series = pd.Series(cached["series"], dtype=float)
    series.index = pd.to_datetime(series.index)
    return series.sort_index()


class CompareRequest(BaseModel):
    portfolioA: PortfolioRequest
    portfolioB: PortfolioRequest
    labelA: str = Field(default="Portfolio A (Active)", max_length=80)
    labelB: str = Field(default="Portfolio B (Alternative)", max_length=80)


class CustomStressRequest(BaseModel):
    portfolio: PortfolioRequest
    scenarioName: str = Field(default="Custom stress scenario", max_length=80)
    classShocks: dict[str, float] = Field(default_factory=dict)
    tickerShocks: dict[str, float] = Field(default_factory=dict)


class FrontierRequest(BaseModel):
    portfolio: PortfolioRequest
    maxWeight: float = Field(default=1.0, gt=0.0, le=1.0)


@app.post("/api/v1/portfolio/frontier")
def efficient_frontier_endpoint(req: FrontierRequest) -> dict[str, Any]:
    weights, portfolio_value, _, _ = _resolve_portfolio_inputs(req.portfolio)
    if len(weights) < 2:
        raise HTTPException(
            status_code=422,
            detail="Efficient Frontier requires at least 2 NSE assets to model diversification.",
        )
    try:
        version = db.get_active_version()
        version_id = version["version_id"]
        cache_key = _canonical_cache_key(
            version_id,
            "frontier_v1",
            weights,
            portfolio_value,
            {"rf": round(req.portfolio.riskFreeRate, 6), "mw": round(req.maxWeight, 4)},
        )
        cached = db.get_cached_response(cache_key)
        if cached is not None:
            return cached

        prices, _ = _prepare_prices_from_db(version, list(weights.keys()))
        names = dashboard.display_names(list(weights.keys()))
        payload = frontier.compute_efficient_frontier(
            prices,
            weights,
            risk_free_rate=req.portfolio.riskFreeRate,
            max_weight=req.maxWeight,
            names=names,
        )
        db.save_cached_response(cache_key, version_id, "frontier_v1", payload)
        return payload
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/portfolio/analyse")
def analyse_portfolio_endpoint(req: PortfolioRequest) -> dict[str, Any]:
    weights, portfolio_value, amounts, mode = _resolve_portfolio_inputs(req)
    try:
        version = db.get_active_version()
        version_id = version["version_id"]
        cache_key = _canonical_cache_key(
            version_id,
            "analyse_v3",
            weights,
            portfolio_value,
            {"rf": round(req.riskFreeRate, 6), "cost_bps": round(req.costBps, 4), "m": mode},
        )
        cached = db.get_cached_response(cache_key)
        if cached is not None:
            return cached

        prices, prepared = _prepare_prices_from_db(version, list(weights.keys()))
        results = _calculate_with_db_classes(prices, weights, portfolio_value)
        bench_series = (
            prices["NIFTYBEES.NS"]
            if "NIFTYBEES.NS" in prices.columns
            else _load_benchmark_series(version_id)
        )
        payload = serialize_portfolio(
            results,
            version_id=version_id,
            data_through=version["end_date"].isoformat(),
            provider=version["provider"],
            risk_free_rate=req.riskFreeRate,
            cost_bps=req.costBps,
            mode=mode,
            amounts=amounts,
            warnings=list(prepared.warnings),
            prepared=prepared,
            benchmark_prices=bench_series,
        )
        db.save_cached_response(cache_key, version_id, "analyse_v3", payload)
        return payload
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/portfolio/compare")
def compare_portfolios_endpoint(req: CompareRequest) -> dict[str, Any]:
    w_a, pv_a, _, _ = _resolve_portfolio_inputs(req.portfolioA)
    w_b, _, _, _ = _resolve_portfolio_inputs(req.portfolioB)
    try:
        version = db.get_active_version()
        version_id = version["version_id"]
        prices_a, _ = _prepare_prices_from_db(version, list(w_a.keys()))
        prices_b, _ = _prepare_prices_from_db(version, list(w_b.keys()))
        bench_series = _load_benchmark_series(version_id)
        all_tickers = sorted(set(w_a) | set(w_b))
        names = dashboard.display_names(all_tickers)
        return decision_tools.compare_portfolios(
            prices_a,
            w_a,
            prices_b,
            w_b,
            portfolio_value_inr=pv_a,
            risk_free_rate=req.portfolioA.riskFreeRate,
            names=names,
            benchmark_prices=bench_series,
            label_a=req.labelA,
            label_b=req.labelB,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/portfolio/compare/export")
def export_comparison_endpoint(req: CompareRequest) -> Response:
    result = compare_portfolios_endpoint(req)
    csv_text = decision_tools.comparison_to_csv(result)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="risklens_comparison_a_vs_b.csv"'},
    )


@app.post("/api/v1/stress/custom")
def custom_stress_endpoint(req: CustomStressRequest) -> dict[str, Any]:
    weights, portfolio_value, _, _ = _resolve_portfolio_inputs(req.portfolio)
    try:
        info = db.get_symbol_info(list(weights.keys()))
        names = dashboard.display_names(list(weights.keys()))
        classes = {tk: info[tk]["asset_class"] if tk in info else "Equity" for tk in weights}
        return decision_tools.custom_stress_shock(
            weights,
            names,
            classes,
            portfolio_value,
            class_shocks=req.classShocks,
            ticker_shocks=req.tickerShocks,
            scenario_name=req.scenarioName,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/portfolio/backtest")
def backtest_portfolio_endpoint(req: PortfolioRequest) -> dict[str, Any]:
    weights, portfolio_value, _, _ = _resolve_portfolio_inputs(req)
    is_default = set(weights) == set(config.TICKERS) and all(
        abs(weights[t] - config.WEIGHTS[t]) < 1e-6 for t in config.TICKERS
    )
    try:
        version = db.get_active_version()
        version_id = version["version_id"]

        if is_default and abs(portfolio_value - config.PORTFOLIO_VALUE_INR) < 1e-2:
            baseline = db.get_baseline_backtest(version_id)
            if baseline is not None:
                return baseline

        cache_key = _canonical_cache_key(version_id, "backtest_v2", weights, portfolio_value)
        cached = db.get_cached_response(cache_key)
        if cached is not None:
            return cached

        prices, _ = _prepare_prices_from_db(version, list(weights.keys()))
        results = _calculate_with_db_classes(prices, weights, portfolio_value)
        bt = dashboard.backtest_portfolio(results)
        label = (
            "Stage 4 baseline (original 5-asset portfolio)"
            if is_default
            else f"Live backtest: {len(weights)} holding{'s' if len(weights) != 1 else ''}"
            + (f" ({dashboard.describe_allocation(weights, results.names)})" if len(weights) <= 6 else "")
        )
        payload = serialize_backtest(
            bt,
            label=label,
            is_baseline=is_default,
            names=results.names,
            portfolio_value=portfolio_value,
        )
        if is_default and abs(portfolio_value - config.PORTFOLIO_VALUE_INR) < 1e-2:
            db.save_baseline_backtest(version_id, payload)
        else:
            db.save_cached_response(cache_key, version_id, "backtest_v2", payload)
        return payload
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/portfolio/export")
def export_portfolio_endpoint(
    req: PortfolioRequest,
    format: Literal["csv", "html", "zip", "pdf"] = Query(default="csv"),
    includeBacktest: bool = Query(default=False),
) -> Response:
    weights, portfolio_value, amounts, mode = _resolve_portfolio_inputs(req)
    try:
        version = db.get_active_version()
        prices, prepared = _prepare_prices_from_db(version, list(weights.keys()))
        results = _calculate_with_db_classes(prices, weights, portfolio_value)

        if format == "pdf":
            bench_series = (
                prices["NIFTYBEES.NS"]
                if "NIFTYBEES.NS" in prices.columns
                else _load_benchmark_series(version["version_id"])
            )
            serialized = serialize_portfolio(
                results,
                version_id=version["version_id"],
                data_through=version["end_date"].isoformat(),
                provider=version["provider"],
                risk_free_rate=req.riskFreeRate,
                cost_bps=req.costBps,
                mode=mode,
                amounts=amounts,
                warnings=list(prepared.warnings),
                prepared=prepared,
                benchmark_prices=bench_series,
            )
            bt_payload = None
            if includeBacktest:
                bt_analysis = dashboard.backtest_portfolio(results)
                is_def = set(weights) == set(config.TICKERS) and all(
                    abs(weights[t] - config.WEIGHTS[t]) < 1e-6 for t in config.TICKERS
                )
                label = (
                    "Stage 4 baseline (original 5-asset portfolio)"
                    if is_def
                    else f"Live backtest: {len(weights)} holding{'s' if len(weights) != 1 else ''}"
                )
                bt_payload = serialize_backtest(
                    bt_analysis, label=label, is_baseline=is_def, names=results.names, portfolio_value=portfolio_value
                )
            pdf_bytes = pdf_report.build_pdf_report(serialized, bt_payload)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="risklens_report.pdf"'},
            )

        if format == "csv":
            csv_text = dashboard_report.build_csv(results)
            return Response(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="risklens_summary.csv"'},
            )
        if format == "html":
            html_bytes = dashboard_report.build_report(results, prepared).encode("utf-8")
            # Stream so self-contained Plotly HTML (>4.5 MB) stays exempt from Vercel's buffered body cap.
            def _iter_html():
                chunk = 64 * 1024
                for i in range(0, len(html_bytes), chunk):
                    yield html_bytes[i : i + chunk]

            return StreamingResponse(
                _iter_html(),
                media_type="text/html; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="risklens_report.html"'},
            )
        bt = dashboard.backtest_portfolio(results) if includeBacktest else None
        bundle = dashboard_report.build_bundle_zip(results, bt)
        return StreamingResponse(
            io.BytesIO(bundle),
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="risklens_bundle.zip"'},
        )
    except db.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
