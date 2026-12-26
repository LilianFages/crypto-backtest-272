"""Read market data and dated compositions from a local directory."""

from pathlib import Path

import pandas as pd

from .market import DataSource, MarketData, latest_snapshot
from ..exceptions import DataError


class CsvSource(DataSource):
    def __init__(self, directory: str):
        self.directory = Path(directory)

    def _read(self, filename: str, date_column: str) -> pd.DataFrame:
        table = pd.read_csv(self.directory / filename, dtype={"coin_id": str})
        table[date_column] = pd.to_datetime(table[date_column], format="%Y-%m-%d")
        if table.empty or table[[date_column, "coin_id"]].isna().any().any():
            raise DataError(f"Missing date or coin_id in {filename}")
        if table["coin_id"].str.strip().eq("").any():
            raise DataError(f"Missing coin_id in {filename}")
        return table

    def _panel(self, filename, date_column, value, first_day, end):
        rows = self._read(filename, date_column)
        if filename == "caps.csv" and "observed_date" in rows:
            observed = pd.to_datetime(rows["observed_date"], format="%Y-%m-%d")
            if observed.isna().any() or (observed >= rows["available_date"]).any():
                raise DataError("Market cap observed_date must precede available_date in caps.csv")
        panel = rows.pivot(index=date_column, columns="coin_id", values=value)
        return panel.sort_index().loc[first_day:end].astype(float)

    def theme_rows(self, theme: str, decision_dates=None) -> pd.DataFrame:
        """Only snapshots used by a rebalance determine the assets to collect."""
        try:
            themes = self._read("themes.csv", "as_of")
            rows = themes[themes["theme"] == theme]
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise DataError(f"Cannot read dated membership from themes.csv: {error}") from error
        if rows.empty:
            raise DataError(f"Unknown theme: {theme}")
        if decision_dates is not None:
            dates = rows["as_of"].drop_duplicates().tolist()
            used = {latest_snapshot(dates, day) for day in decision_dates}
            rows = rows[rows["as_of"].isin(used)]
        if rows.duplicated(["as_of", "coin_id"]).any():
            raise DataError(f"Duplicate membership for {theme}")
        return rows

    def load(self, universe, first_day, end, need_caps, decision_dates=None) -> MarketData:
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
                rows = self.theme_rows(universe["theme"], decision_dates)
                if "pair" in rows:
                    pairs = assets.set_index("coin_id")["pair"]
                    mismatches = rows["pair"].isna() | rows["coin_id"].map(pairs).ne(rows["pair"])
                    if mismatches.any():
                        coins = rows.loc[mismatches, "coin_id"].unique().tolist()
                        raise DataError(f"Inconsistent theme pair for {coins}")
                members = rows.groupby("as_of")["coin_id"].agg(list).to_dict()

            prices = self._panel("prices.csv", "date", "close", first_day, end)
            caps = pd.DataFrame()
            if need_caps:
                caps = self._panel("caps.csv", "available_date", "cap_usd", first_day, end)
            return MarketData(prices, caps, first_close, members)
        except (OSError, KeyError, ValueError, TypeError, AttributeError) as error:
            raise DataError(f"Invalid CSV data in {self.directory}: {error}") from error
