"""A small imaginary market for the dashboard tests. Nothing here uses the internet.

Every asset has a TRUE price series. The fake NSE files always show the truth. The fake
Yahoo download shows the truth too, unless a test damages it on purpose.
"""

import numpy as np
import pandas as pd

from risklens import config, custom_data
from risklens.clean_data import save_clean_prices, stage1_inputs
from risklens.nse_data import NseUnavailable

CALENDAR = pd.bdate_range("2022-01-03", "2025-06-30", name="Date")
START, END = "2022-01-03", "2025-07-01"
CRISES = {"Test crisis": ("2025-04-02", "2025-04-07", "Imaginary event")}


class Market:
    def __init__(self):
        self.damage = {}  # ticker -> function that changes the Yahoo table
        self.truth_change = {}  # ticker -> function that changes the true prices
        self.offline = False
        self.not_traded = set()  # (symbol, day)
        self.nse_days = []

    def truth(self, ticker: str) -> pd.Series:
        seed = sum(ord(c) * (i + 1) for i, c in enumerate(ticker))
        returns = np.random.default_rng(seed).normal(0.0004, 0.011, len(CALENDAR))
        prices = pd.Series(100 * np.cumprod(1 + returns), index=CALENDAR)
        return self.truth_change.get(ticker, lambda p: p)(prices)

    def download(self, ticker: str) -> pd.DataFrame:
        if self.offline or ticker == "EMAMILTD.NS":  # listed on NSE, but unknown to this imaginary Yahoo
            raise custom_data.DataBlocked([f"{ticker.removesuffix('.NS')}: Yahoo returned no prices."])
        table = pd.DataFrame({"close": self.truth(ticker), "dividend": 0.0, "split": 0.0})
        return self.damage.get(ticker, lambda t: t)(table)

    def official(self, day: pd.Timestamp) -> pd.DataFrame:
        if self.offline:
            raise NseUnavailable(f"The official NSE file for {day:%d %b %Y} could not be read")
        self.nse_days.append(day)
        rows = {}
        for symbol in ("INFY", "ITC", "NIFTYBEES", "GOLDBEES", "LIQUIDBEES", "WIPRO", "LT", "SBIN"):
            if (symbol, day) in self.not_traded:
                continue
            prices = self.truth(f"{symbol}.NS")
            place = prices.index.get_loc(day)
            rows[symbol] = {"close": prices.iloc[place], "previous_close": prices.iloc[place - 1]}
        return pd.DataFrame(rows).T


def install(market: Market, monkeypatch, tmp_path) -> pd.DataFrame:
    """Point the project at the imaginary market. Returns the verified prices of the original assets."""
    settings = {
        "START_DATE": START, "END_DATE": END, "NON_TRADING_DATES": {}, "CRISIS_PERIODS": CRISES,
        "RAW_FILE": tmp_path / "raw.csv", "CLEAN_FILE": tmp_path / "clean" / "clean.csv",
        "AUTO_VERIFIED_FILE": tmp_path / "clean" / "auto_verified_closes.csv",
        "CUSTOM_FOLDER": tmp_path / "data" / "custom", "NSE_FOLDER": tmp_path / "data" / "nse",
        "LOG_FILE": tmp_path / "outputs" / "cleaning_log.csv",
        "STAGE4_FOLDER": tmp_path / "outputs" / "stage4",
    }
    for name, value in settings.items():
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(custom_data, "download_history", market.download)
    monkeypatch.setattr(custom_data, "official_closes", market.official)
    verified = pd.DataFrame({ticker: market.truth(ticker) for ticker in config.TICKERS})
    save_clean_prices(verified, config.CLEAN_FILE, stage1_inputs())
    return verified
