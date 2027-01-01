"""Download market data from Binance and CoinGecko."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
from binance.client import Client

from crypto_backtest.data.binance import daily_closes
from crypto_backtest.data.coingecko import CoinGecko
from crypto_backtest.data.csv_source import CsvSource
from crypto_backtest.data.market import MarketData
from crypto_backtest.data.source import DataSource
from crypto_backtest.data.universe import Universe
from crypto_backtest.exceptions import ApiError, DataError

DAY = pd.Timedelta(days=1)


def utc_today() -> pd.Timestamp:
    """Return the current day in UTC."""
    return pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


class ApiSource(DataSource):
    """Download the data, save them in CSV files, then read these files with CsvSource."""

    def __init__(self, directory: str | Path, on_progress: Callable[[int, int], None] | None = None):
        super().__init__(directory)
        self.on_progress = on_progress  # Called after each coin: number of coins done, total.

    def load(self, universe: Universe, first_day: pd.Timestamp, start: pd.Timestamp,
             end: pd.Timestamp, need_caps: bool) -> MarketData:
        """Download the universe once. The folder can then be used with the source 'csv'."""
        self.check_request(start, end, need_caps)
        tables = self.download(universe, first_day, start, end, need_caps)
        self.directory.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            table.to_csv(self.directory / f"{name}.csv", index=False)
        return CsvSource(self.directory).load(universe, first_day, start, end, need_caps)

    def check_request(self, start: pd.Timestamp, end: pd.Timestamp, need_caps: bool) -> None:
        """Refuse a download that is impossible or that would overwrite existing data."""
        if (self.directory / "assets.csv").exists():
            raise DataError(f"{self.directory} already contains data: use 'csv' or another folder")
        if end >= utc_today():
            raise DataError("The end date must be before today")
        if need_caps and start - DAY <= utc_today() - 365 * DAY:
            raise DataError("CoinGecko only provides the market caps of the last 365 days")

    def download(self, universe: Universe, first_day: pd.Timestamp, start: pd.Timestamp,
                 end: pd.Timestamp, need_caps: bool) -> dict[str, pd.DataFrame]:
        """Return the tables to save, by file name."""
        gecko = CoinGecko()
        binance = Client(ping=False, requests_params={"timeout": 20})
        warm_up = start - first_day
        assets, prices, caps, excluded = [], [], [], []

        pairs = universe.find_pairs(gecko)
        for i, (coin, pair) in enumerate(pairs.items()):
            if self.on_progress:
                self.on_progress(i, len(pairs))
            try:
                first_close, closes = daily_closes(binance, pair, first_day, end)
                # The coin can be selected once it has enough price history.
                first_decision = max(start, first_close + warm_up) - DAY
                if need_caps and first_decision < end:
                    caps.append(gecko.market_caps(coin, first_decision, end - DAY))
            except ApiError:
                raise  # The download failed: the coin itself is not the problem.
            except DataError as error:
                if universe.all_coins_required:
                    raise
                excluded.append({"coin_id": coin, "reason": str(error)})
                continue
            assets.append({"coin_id": coin, "pair": pair, "first_close": first_close})
            closes.insert(1, "coin_id", coin)
            prices.append(closes)

        if not assets:
            raise DataError("No usable coin in this universe")
        tables = {"assets": pd.DataFrame(assets), "prices": pd.concat(prices)}
        if caps:
            tables["caps"] = pd.concat(caps)
        if not universe.all_coins_required:
            tables["universe"] = pd.DataFrame({
                "coin_id": tables["assets"]["coin_id"],
                "universe": universe.name,
                "observed_date": utc_today(),
            })
            tables["excluded"] = pd.DataFrame(excluded, columns=["coin_id", "reason"])
        return tables
