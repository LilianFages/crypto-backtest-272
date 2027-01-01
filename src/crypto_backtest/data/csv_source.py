"""Read market data from CSV files."""

import pandas as pd

from crypto_backtest.data.market import MarketData
from crypto_backtest.data.source import DataSource
from crypto_backtest.data.universe import Universe
from crypto_backtest.exceptions import DataError


class CsvSource(DataSource):
    """Read a folder that contains assets.csv, prices.csv and caps.csv."""

    def read_table(self, filename: str, date_column: str, value: str) -> pd.DataFrame:
        """Return a table with one row per day and one column per coin."""
        rows = pd.read_csv(self.directory / filename, parse_dates=[date_column])
        return rows.pivot(index=date_column, columns="coin_id", values=value)

    def load(self, universe: Universe, first_day: pd.Timestamp, start: pd.Timestamp,
             end: pd.Timestamp, need_caps: bool) -> MarketData:
        """Read the files and keep the coins of the universe."""
        try:
            assets = pd.read_csv(self.directory / "assets.csv", parse_dates=["first_close"])
            first_close = assets.set_index("coin_id")["first_close"]
            coins = universe.read_coins(self.directory)
            unknown = [coin for coin in coins if coin not in first_close.index]
            if unknown:
                raise DataError(f"No data for {unknown} in {self.directory}")

            prices = self.read_table("prices.csv", "date", "close")
            caps = pd.DataFrame()
            if need_caps:
                caps = self.read_table("caps.csv", "available_date", "cap_usd")
        except (OSError, KeyError, ValueError) as error:
            raise DataError(f"Invalid data in {self.directory}: {error}") from error
        return MarketData(prices, caps, first_close[coins])
