"""Run every Stage 4 calculation and save the results."""

import json
from pathlib import Path

import pandas as pd

from risklens import backtest_report, backtesting, config, stress, stress_report
from risklens.analytics import PortfolioAnalysis
from risklens.backtest_report import BacktestAnalysis
from risklens.clean_data import stage1_inputs
from risklens.data_loader import file_fingerprint
from risklens.risk_models import estimate_risk
from risklens.stress_report import StressAnalysis

OUTPUT_FILES = [
    "backtest_report.html", "backtest_summary.md", "backtest_results.csv", "aligned_forecasts.csv",
    "exceptions_by_year.csv", "kupiec_power.csv", "stress_report.html", "stress_summary.md",
    "crisis_results.csv", "crisis_contributions.csv", "hypothetical_results.csv",
    "regime_comparison.csv", "regime_exceptions.csv",
    "record.json",
]


def backtest_settings(weights: dict[str, float]) -> dict:
    """Everything that decides the backtest results. The dashboard compares it with the current settings."""
    return {
        "clean_data": stage1_inputs(),
        "weights": {ticker: float(weight) for ticker, weight in sorted(weights.items())},
        "windows": list(config.VAR_WINDOWS),
        "confidence_levels": list(config.CONFIDENCE_LEVELS),
        "ewma_lambda": config.EWMA_LAMBDA,
        "significance": config.SIGNIFICANCE,
    }


def analyse(prices: pd.DataFrame, portfolio: PortfolioAnalysis) -> tuple[BacktestAnalysis, StressAnalysis]:
    returns = portfolio.returns
    window, confidence = config.VAR_WINDOWS[0], config.CONFIDENCE_LEVELS[0]
    estimates = estimate_risk(
        returns["Portfolio"], config.VAR_WINDOWS, config.CONFIDENCE_LEVELS, config.EWMA_LAMBDA
    )

    aligned = backtesting.align_losses(returns["Portfolio"], estimates.rolling)
    results = backtesting.backtest(aligned)
    days = int(results["days"].iloc[0])
    backtests = BacktestAnalysis(
        aligned=aligned, results=results,
        yearly={level: backtesting.exceptions_by_year(aligned, window, level) for level in config.CONFIDENCE_LEVELS},
        power=backtesting.kupiec_power(sorted({250, 500, days}), config.CONFIDENCE_LEVELS, config.SIGNIFICANCE),
        window=window, significance=config.SIGNIFICANCE, weights=portfolio.weights,
    )

    crises, contributions = stress.crisis_analysis(
        returns.drop(columns="Portfolio"), portfolio.weights, config.CRISIS_PERIODS, prices.index[0]
    )
    volatile, threshold = stress.volatile_days(returns["Portfolio"], config.VOLATILITY_DAYS)
    regimes, correlations = stress.compare_regimes(returns, volatile)
    latest = estimates.latest.query("model == 'Historical' and window == @window and confidence == @confidence")
    stresses = StressAnalysis(
        crises=stress.add_var_context(crises, aligned, window, confidence), crisis_contributions=contributions,
        scenarios=stress.hypothetical_losses(config.HYPOTHETICAL_SHOCKS, portfolio.weights),
        shocks=config.HYPOTHETICAL_SHOCKS, regimes=regimes, correlations=correlations,
        regime_exceptions=stress.exceptions_by_regime(aligned, volatile, window), returns=returns, volatile=volatile,
        threshold=threshold, volatility_days=config.VOLATILITY_DAYS, latest_var=float(latest["var"].iloc[0]),
        confidence=confidence, window=window, portfolio_value=config.PORTFOLIO_VALUE_INR, names=config.TICKERS,
    )
    return backtests, stresses


def save_stage4(backtests: BacktestAnalysis, stresses: StressAnalysis, folder: Path) -> None:
    """Write every Stage 4 output into folder."""
    def csv(table: pd.DataFrame, name: str, index: bool = False) -> None:
        table.to_csv(folder / name, index=index, date_format="%Y-%m-%d")

    csv(backtests.results, "backtest_results.csv")
    csv(backtests.aligned, "aligned_forecasts.csv")
    csv(pd.concat([t.assign(confidence=level) for level, t in backtests.yearly.items()]), "exceptions_by_year.csv")
    csv(backtests.power, "kupiec_power.csv")
    csv(stresses.crises, "crisis_results.csv")
    csv(stresses.crisis_contributions, "crisis_contributions.csv", index=True)
    csv(stresses.scenarios, "hypothetical_results.csv", index=True)
    csv(stresses.regimes, "regime_comparison.csv")
    csv(stresses.regime_exceptions, "regime_exceptions.csv")
    for module, analysis, name in [(backtest_report, backtests, "backtest"), (stress_report, stresses, "stress")]:
        (folder / f"{name}_report.html").write_text(module.build_html(analysis), encoding="utf-8")
        (folder / f"{name}_summary.md").write_text(module.build_markdown(analysis), encoding="utf-8")

    record = {
        "settings": backtest_settings(backtests.weights.to_dict()),
        "files": {name: file_fingerprint(folder / name) for name in OUTPUT_FILES if name != "record.json"},
    }
    (folder / "record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
