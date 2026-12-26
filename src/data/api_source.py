"""Collect an explicit basket once and store it in the same format as CsvSource."""

from contextlib import closing
from pathlib import Path

import pandas as pd
from binance.client import Client

from ..exceptions import DataError
from .binance import daily_closes
from .coingecko import CoinGecko
from .csv_source import CsvSource
from .market import DataSource, MarketData


class ApiSource(DataSource):
    def __init__(self, directory: str):
        self.directory = Path(directory)

    def load(self, universe, first_day, end, need_caps) -> MarketData:
        if end >= pd.Timestamp.now(tz="UTC").tz_localize(None).normalize():
            raise DataError("Use a completed UTC day as the end date")
        if "theme" in universe:
            raise DataError("A historical theme requires dated membership in CSV mode")
        if any((self.directory / name).exists() for name in ("assets.csv", "prices.csv", "caps.csv")):
            raise DataError("Choose a new download folder or replay the existing one with source='csv'")

        try:
            self._download(universe["coins"], first_day, end, need_caps)
        except (OSError, KeyError, TypeError, IndexError, ValueError, AttributeError) as error:
            raise DataError(f"Cannot collect market data: {error}") from error

        # Use the same validation, date alignment and data types on every replay.
        return CsvSource(self.directory).load(universe, first_day, end, need_caps)

    def _download(self, coins, first_day, end, need_caps):
        gecko = CoinGecko()
        binance = Client(ping=False, requests_params={"timeout": 20})
        assets, prices, caps = [], [], []
        with closing(gecko.client.session), closing(binance.session):
            pairs = gecko.pairs_for(coins)
            for coin in coins:
                pair = pairs[coin]
                listing, closes = daily_closes(binance, pair, first_day, end)
                assets.append({"coin_id": coin, "pair": pair, "first_close": listing})
                if closes.empty:
                    continue
                prices.append(pd.DataFrame({"date": closes.index, "coin_id": coin, "close": closes.values}))
                if need_caps:
                    caps.append(gecko.market_caps(coin, max(first_day, listing), end))

        if not prices:
            raise DataError("No requested asset was listed during the period")
        # No files are written until all network requests have succeeded.
        self.directory.mkdir(parents=True, exist_ok=True)
        tables = {"assets": pd.DataFrame(assets), "prices": pd.concat(prices)}
        if caps:
            tables["caps"] = pd.concat(caps)
        for name, table in tables.items():
            table.to_csv(self.directory / f"{name}.csv", index=False, date_format="%Y-%m-%d", mode="x")
