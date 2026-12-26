"""CSV adapter for the offline example. No network calls."""

from pathlib import Path

import pandas as pd

from .market import DataSource, MarketData
from ..exceptions import DataError


class CsvSource(DataSource):
    def __init__(self, directory: str):
        self.directory = Path(directory)

    def _read(self, filename: str, date_column: str) -> pd.DataFrame:
        table = pd.read_csv(self.directory / filename, dtype={"coin_id": str})
        table[date_column] = pd.to_datetime(table[date_column], format="%Y-%m-%d")
        if table.empty or table[[date_column, "coin_id"]].isna().any().any():
            raise DataError(f"Missing date or coin_id in {filename}")
        return table

    def _panel(self, filename, date_column, value, first_day, end):
        rows = self._read(filename, date_column)
        panel = rows.pivot(index=date_column, columns="coin_id", values=value)
        return panel.sort_index().loc[first_day:end].astype(float)

    def load(self, universe, first_day, end, need_caps) -> MarketData:
        try:
            assets = self._read("assets.csv", "first_close")
            if assets.pair.fillna("").astype(str).str.strip().eq("").any():
                raise DataError("Missing pair in assets.csv")
            if assets.coin_id.duplicated().any() or assets.pair.duplicated().any():
                raise DataError("Duplicate coin_id or pair in assets.csv")
            first_close = assets.set_index("coin_id")["first_close"]

            if "coins" in universe:
                members = {first_day: universe["coins"]}
            else:
                themes = self._read("themes.csv", "as_of")
                rows = themes[themes["theme"] == universe["theme"]]
                if rows.empty or rows.duplicated(["as_of", "coin_id"]).any():
                    raise DataError("Unknown theme or duplicate membership")
                members = rows.groupby("as_of")["coin_id"].agg(list).to_dict()

            prices = self._panel("prices.csv", "date", "close", first_day, end)
            caps = pd.DataFrame()
            if need_caps:
                caps = self._panel("caps.csv", "available_date", "cap_usd", first_day, end)
            return MarketData(prices, caps, first_close, members)
        except (OSError, KeyError, ValueError, TypeError, AttributeError) as error:
            raise DataError(f"Invalid CSV data in {self.directory}: {error}") from error
