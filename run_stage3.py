"""Stage 3: Value at Risk and Expected Shortfall. Run after Stage 1: python run_stage3.py"""

import sys

from risklens import config
from risklens.analytics import analyse_portfolio
from risklens.clean_data import load_clean_prices, stage1_inputs
from risklens.outputs import publish, stopped_message
from risklens.risk_report import (
    OUTPUT_FILES, analyse_risk, latest_table, rupees, save_risk_results, uncertainty_table, window_table
)


def main() -> None:
    try:
        # The Stage 2 function gives the portfolio returns. They are recalculated from the
        # validated prices, so an outdated Stage 2 CSV can never be used by mistake.
        prices = load_clean_prices(config.CLEAN_FILE, stage1_inputs())
        portfolio = analyse_portfolio(prices, config.WEIGHTS, config.TRADING_DAYS_PER_YEAR)
        analysis = analyse_risk(
            portfolio.returns["Portfolio"], config.VAR_WINDOWS, config.CONFIDENCE_LEVELS,
            config.EWMA_LAMBDA, config.PORTFOLIO_VALUE_INR,
        )
        publish(config.STAGE3_FOLDER, OUTPUT_FILES, lambda folder: save_risk_results(analysis, folder))
    except (ValueError, OSError) as problem:
        sys.exit(stopped_message(problem, config.STAGE3_FOLDER))

    returns = analysis.returns
    print(f"Portfolio returns: {len(returns)}, {returns.index[0]:%d %b %Y} to {returns.index[-1]:%d %b %Y}")
    print(f"Hypothetical portfolio: {rupees(config.PORTFOLIO_VALUE_INR)}. Losses are positive numbers.")
    print(f"\nONE-DAY RISK FOR THE FIRST TRADING DAY AFTER {returns.index[-1]:%d %b %Y}".upper())
    print(latest_table(analysis).to_string(index=False))
    print("\nROLLING ESTIMATES: WINDOWS COMPARED ON COMMON DATES")
    print(window_table(analysis.window_comparison).to_string(index=False))
    print("\nSAMPLING UNCERTAINTY OF THE HISTORICAL MODEL")
    print(uncertainty_table(analysis.uncertainty).to_string(index=False))
    print("\nSaved in outputs/stage3. Open risk_report.html in your browser.")


if __name__ == "__main__":
    main()
