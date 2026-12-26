"""Collect market data for a fixed basket or a dated theme, then replay from CSV."""

from contextlib import closing
from pathlib import Path

import pandas as pd
from binance.client import Client

from ..exceptions import DataError
from .binance import daily_closes
from .coingecko import CoinGecko
from .csv_source import CsvSource
from .market import DataSource, MarketData, latest_snapshot


def utc_today() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


class ApiSource(DataSource):
    def __init__(self, directory: str):
        self.directory = Path(directory)

    def load(self, universe, first_day, end, need_caps, decision_dates=None) -> MarketData:
        today = utc_today()
        if end >= today:
            raise DataError("Use a completed UTC day as the end date")
        if any((self.directory / name).exists() for name in ("assets.csv", "prices.csv", "caps.csv")):
            raise DataError("Choose a new download folder or replay the existing one with source='csv'")

        if need_caps and decision_dates and min(decision_dates) <= today - pd.Timedelta(days=365):
            raise DataError("First decision is outside the 365-day market cap window. Use archived CSV data.")

        csv = CsvSource(self.directory)
        pairs = None
        if "coins" in universe:
            coins = universe["coins"]
            members = {first_day: coins}
        else:
            if not decision_dates:
                raise DataError("A dated theme requires decision dates")
            rows = csv.theme_rows(universe["theme"], decision_dates)
            coins = sorted(rows["coin_id"].unique())
            members = rows.groupby("as_of")["coin_id"].agg(list).to_dict()
            if "pair" in rows:
                pairs = self._recorded_pairs(rows)

        last_window_start = None
        if need_caps and decision_dates:
            # The first warm-up window runs from first_day to the first decision.
            lookback = min(decision_dates) - first_day
            last_window_start = {}
            for day in sorted(decision_dates):
                for coin in members[latest_snapshot(members, day)]:
                    last_window_start[coin] = day - lookback

        try:
            self._download(coins, first_day, end, need_caps, pairs, last_window_start)
        except (OSError, KeyError, TypeError, IndexError, ValueError, AttributeError) as error:
            raise DataError(f"Cannot collect market data: {error}") from error

        # Use the same validation, date alignment and data types on every replay.
        return csv.load(universe, first_day, end, need_caps, decision_dates)

    @staticmethod
    def _recorded_pairs(rows) -> dict[str, str]:
        """A single price series cannot represent a pair change or a reused ticker."""
        mapping = rows[["coin_id", "pair"]].drop_duplicates()
        if not mapping["pair"].astype(str).str.fullmatch(r"[A-Z0-9]+USDT").all():
            raise DataError("Expected Binance USDT pairs in themes.csv")
        if mapping["coin_id"].duplicated().any() or mapping["pair"].duplicated().any():
            raise DataError("Ambiguous coin_id or pair in themes.csv")
        return mapping.set_index("coin_id")["pair"].to_dict()

    def _download(self, coins, first_day, end, need_caps, pairs=None, last_window_start=None):
        gecko = CoinGecko()
        binance = Client(ping=False, requests_params={"timeout": 20})
        assets, prices, caps = [], [], []
        with closing(gecko.client.session), closing(binance.session):
            if pairs is None:
                pairs = gecko.pairs_for(coins)
            for coin in coins:
                pair = pairs[coin]
                listing, closes = daily_closes(binance, pair, first_day, end)
                assets.append({"coin_id": coin, "pair": pair, "first_close": listing})
                if closes.empty:
                    continue
                prices.append(pd.DataFrame({"date": closes.index, "coin_id": coin, "close": closes.values}))
                if need_caps:
                    if last_window_start is not None and listing > last_window_start[coin]:
                        # This coin cannot pass the history requirement at any of its decisions.
                        continue
                    caps.append(gecko.market_caps(coin, max(first_day, listing), end))

        if not prices:
            raise DataError("No requested asset was listed during the period")
        if need_caps and not caps:
            raise DataError("No eligible asset for the requested capitalisations")
        # No files are written until all network requests have succeeded.
        self.directory.mkdir(parents=True, exist_ok=True)
        tables = {"assets": pd.DataFrame(assets), "prices": pd.concat(prices)}
        if caps:
            tables["caps"] = pd.concat(caps)
        for name, table in tables.items():
            table.to_csv(self.directory / f"{name}.csv", index=False, date_format="%Y-%m-%d", mode="x")
