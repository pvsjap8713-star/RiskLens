"""Stage 4: VaR backtesting and stress testing. Run after Stage 1: python run_stage4.py"""

import sys

from risklens import backtest_report, config, stress_report
from risklens.analytics import analyse_portfolio
from risklens.clean_data import load_clean_prices, stage1_inputs
from risklens.outputs import publish, stopped_message
from risklens.stage4 import OUTPUT_FILES, analyse, save_stage4


def main() -> None:
    try:
        prices = load_clean_prices(config.CLEAN_FILE, stage1_inputs())
        portfolio = analyse_portfolio(prices, config.WEIGHTS, config.TRADING_DAYS_PER_YEAR)
        backtests, stresses = analyse(prices, portfolio)
        publish(config.STAGE4_FOLDER, OUTPUT_FILES, lambda folder: save_stage4(backtests, stresses, folder))
    except (ValueError, OSError) as problem:
        sys.exit(stopped_message(problem, config.STAGE4_FOLDER))

    results = backtests.results
    print(f"PART A: VaR BACKTESTING, {results['days'].iloc[0]} forecasts, "
          f"{results['first_date'].iloc[0]:%d %b %Y} to {results['last_date'].iloc[0]:%d %b %Y}")
    print(backtest_report.coverage_table(backtests).drop(columns="Forecasts").to_string(index=False))
    print("\nCLUSTERING (Christoffersen, simulated p-values)")
    clustering = backtest_report.clustering_table(backtests)
    print(clustering[["Confidence", "Window", "Model", "Independence p (simulated)", "Independent?",
                      "Conditional coverage p (simulated)", "Correct overall?"]].to_string(index=False))
    print("'Not rejected' is not proof that a model is accurate.")

    print("\nPART B: STRESS TESTING\nPast crises, with today's weights")
    print(stress_report.crisis_table(stresses).drop(columns="Period").to_string(index=False))
    print("\nHypothetical scenarios (invented, no probability)")
    print(stress_report.scenario_table(stresses).to_string(index=False))
    print("\nNormal and volatile days")
    print(stress_report.regime_table(stresses.regimes).to_string(index=False))
    print("\nSaved in outputs/stage4. Open backtest_report.html and stress_report.html in your browser.")


if __name__ == "__main__":
    main()
