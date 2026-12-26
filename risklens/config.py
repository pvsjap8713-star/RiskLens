"""Project settings. Change them here, not inside other files."""

from pathlib import Path

# Yahoo symbol -> readable name. ".NS" means the NSE listing.
TICKERS: dict[str, str] = {
    "HDFCBANK.NS": "HDFC Bank",
    "TCS.NS": "TCS",
    "RELIANCE.NS": "Reliance Industries",
    "SUNPHARMA.NS": "Sun Pharma",
    "GOLDBEES.NS": "Nippon India Gold ETF",
}

# Dynamic mode (END_DATE = None) downloads real data through the latest completed NSE session.
# Pass --end 2026-11-30 to run_stage1.py to reproduce the original Stage 1b/4 case-study snapshot.
START_DATE = "2018-01-01"
PINNED_END_DATE = "2026-12-01"  # yfinance EXCLUDES this date, so the snapshot ends 30 Nov 2026
END_DATE: str | None = None

# Flag any one-day move bigger than this for a human to investigate.
LARGE_MOVE_LIMIT = 0.20  # 20%

# Dates Yahoo shows as trading days although the exchange was closed.
NON_TRADING_DATES: dict[str, str] = {
    "2026-01-15": "NSE holiday (Maharashtra municipal elections)",
}

# Share of the portfolio in each asset. Must cover every ticker and add up to 1.
# The portfolio is reset to these weights at every close (daily rebalancing).
WEIGHTS: dict[str, float] = {
    "HDFCBANK.NS": 0.20,
    "TCS.NS": 0.20,
    "RELIANCE.NS": 0.20,
    "SUNPHARMA.NS": 0.20,
    "GOLDBEES.NS": 0.20,
}

# Convention used to turn daily figures into yearly ones.
TRADING_DAYS_PER_YEAR = 252
# Default annualised risk-free rate (editable in dashboard; approximate INR T-bill assumption, not a live feed).
DEFAULT_RISK_FREE_RATE = 0.065

# Stage 3: one-day Value at Risk and Expected Shortfall.
CONFIDENCE_LEVELS = (0.99, 0.95)  # the first one is the headline
VAR_WINDOWS = (252, 500)  # trading days; the first one is the headline
EWMA_LAMBDA = 0.94  # RiskMetrics value for daily data
PORTFOLIO_VALUE_INR = 1_000_000  # hypothetical, used only to express losses in rupees

# Stage 4: backtesting and stress testing.
SIGNIFICANCE = 0.05  # a test rejects a model when its p-value is below this
VOLATILITY_DAYS = 20  # days used to decide whether a day belongs to a volatile period

# Historical crises: name -> (last close before the fall, last day of the fall, what happened).
# Market crises run between closing levels of the Nifty 50, not of this portfolio.
CRISIS_PERIODS: dict[str, tuple[str, str, str]] = {
    "IL&FS credit squeeze 2018": ("2018-08-28", "2018-10-26", "Default at IL&FS strained lending in India"),
    "COVID-19 crash 2020": ("2020-01-14", "2020-03-23", "Pandemic and lockdowns"),
    "Ukraine war 2022": ("2022-02-15", "2022-03-07", "Russia's invasion of Ukraine"),
    "Election result 2024": ("2024-06-03", "2024-06-04", "Result differed from exit polls; one day"),
    "US tariffs 2025": ("2025-04-02", "2025-04-07", "US tariff announcement"),
    "Gold price fall 2026": ("2026-01-29", "2026-02-02", "Gold ETF fell sharply; chosen from this portfolio's data"),
    "Iran war and oil 2026": ("2026-02-27", "2026-03-30", "Conflict with Iran and a jump in oil prices"),
}

# HYPOTHETICAL one-step price changes. Round numbers chosen for illustration:
# they are not forecasts and have no probability attached.
HYPOTHETICAL_SHOCKS: dict[str, dict[str, float]] = {
    "Broad equity fall": {
        "HDFCBANK.NS": -0.10, "TCS.NS": -0.10, "RELIANCE.NS": -0.10, "SUNPHARMA.NS": -0.10, "GOLDBEES.NS": 0.00},
    "Severe equity crash, gold rises": {
        "HDFCBANK.NS": -0.30, "TCS.NS": -0.30, "RELIANCE.NS": -0.30, "SUNPHARMA.NS": -0.30, "GOLDBEES.NS": 0.05},
    "Everything falls together": {
        "HDFCBANK.NS": -0.20, "TCS.NS": -0.20, "RELIANCE.NS": -0.20, "SUNPHARMA.NS": -0.20, "GOLDBEES.NS": -0.15},
    "Banking shock": {
        "HDFCBANK.NS": -0.25, "TCS.NS": -0.05, "RELIANCE.NS": -0.10, "SUNPHARMA.NS": -0.05, "GOLDBEES.NS": 0.03},
    "Technology shock": {
        "HDFCBANK.NS": -0.05, "TCS.NS": -0.25, "RELIANCE.NS": -0.05, "SUNPHARMA.NS": -0.05, "GOLDBEES.NS": 0.00},
    "Gold price crash": {
        "HDFCBANK.NS": 0.00, "TCS.NS": 0.00, "RELIANCE.NS": 0.00, "SUNPHARMA.NS": 0.00, "GOLDBEES.NS": -0.20},
}

# Dashboard: general HYPOTHETICAL shocks for portfolios other than the original five assets.
CLASS_SHOCKS: dict[str, dict[str, float]] = {
    "Broad equity fall": {"Equity": -0.10, "Hybrid": -0.05, "Precious metal": 0.00, "Debt or cash": 0.00},
    "Severe equity crash, gold rises": {"Equity": -0.30, "Hybrid": -0.15, "Precious metal": 0.05, "Debt or cash": 0.00},
    "Everything falls together": {"Equity": -0.20, "Hybrid": -0.11, "Precious metal": -0.15, "Debt or cash": -0.02},
}
MIN_ASSETS, MAX_ASSETS = 2, 7  # seven is the most that the charts can show clearly

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_FILE = PROJECT_ROOT / "data" / "raw" / "adjusted_close.csv"  # never edited
CLEAN_FILE = PROJECT_ROOT / "data" / "clean" / "adjusted_close_clean.csv"
AUTO_VERIFIED_FILE = PROJECT_ROOT / "data" / "clean" / "auto_verified_closes.csv"
VERIFIED_FILE = PROJECT_ROOT / "reference" / "verified_closes.csv"
EXTREME_MOVES_FILE = PROJECT_ROOT / "reference" / "verified_extreme_moves.csv"
REPORT_FILE = PROJECT_ROOT / "outputs" / "data_quality_report.md"
LOG_FILE = PROJECT_ROOT / "outputs" / "cleaning_log.csv"
CHART_FILE = PROJECT_ROOT / "outputs" / "rebased_prices.html"
STAGE1_FAILED_FOLDER = PROJECT_ROOT / "outputs" / "stage1_failed"  # evidence from a rejected run
STAGE2_FOLDER = PROJECT_ROOT / "outputs" / "stage2"
STAGE3_FOLDER = PROJECT_ROOT / "outputs" / "stage3"
STAGE4_FOLDER = PROJECT_ROOT / "outputs" / "stage4"
SYMBOLS_FILE = PROJECT_ROOT / "reference" / "nse_symbols.csv"
SYMBOL_CHANGES_FILE = PROJECT_ROOT / "reference" / "nse_symbol_changes.csv"
CUSTOM_FOLDER = PROJECT_ROOT / "data" / "custom"  # raw downloads of assets chosen in the dashboard
NSE_FOLDER = PROJECT_ROOT / "data" / "nse"  # official daily files, downloaded once
