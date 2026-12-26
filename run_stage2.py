"""Stage 2: portfolio analytics. Run after Stage 1: python run_stage2.py"""

import sys

from risklens import config
from risklens.analytics import analyse_portfolio
from risklens.clean_data import load_clean_prices, stage1_inputs
from risklens.outputs import publish, stopped_message
from risklens.portfolio_report import (
    OUTPUT_FILES, performance_table, risk_table, save_results, with_names
)


def main() -> None:
    try:
        prices = load_clean_prices(config.CLEAN_FILE, stage1_inputs())
        analysis = analyse_portfolio(prices, config.WEIGHTS, config.TRADING_DAYS_PER_YEAR)
        # New files replace the old ones only after all of them were written.
        publish(
            config.STAGE2_FOLDER, OUTPUT_FILES,
            lambda folder: save_results(analysis, config.TICKERS, folder),
        )
    except (ValueError, OSError) as problem:
        sys.exit(stopped_message(problem, config.STAGE2_FOLDER))

    print(f"Validated clean prices: {prices.shape[0]} rows, {prices.shape[1]} assets")
    print(f"Period: {prices.index[0]:%d %b %Y} to {prices.index[-1]:%d %b %Y}, "
          f"{len(analysis.returns)} daily returns")

    named = with_names(analysis, config.TICKERS)
    summary = performance_table(named.performance)
    print("\nPERFORMANCE")
    print(summary.drop(columns=["Best day", "Worst day"]).to_string(index=False))
    print("\nRISK CONTRIBUTIONS")
    print(risk_table(named.risk).to_string(index=False))
    print("\nCORRELATION OF DAILY RETURNS")
    print((named.correlation.round(2) + 0.0).to_string())

    print("\nSaved in outputs/stage2. Open portfolio_report.html in your browser.")


if __name__ == "__main__":
    main()
