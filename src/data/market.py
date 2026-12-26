"""Common data contract. All dates label completed UTC days."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import pandas as pd

from ..exceptions import DataError


def latest_snapshot(dates, as_of: pd.Timestamp) -> pd.Timestamp:
    """Use only the last complete composition known at the decision date."""
    available = [date for date in dates if date <= as_of]
    if not available:
        raise DataError(f"No universe snapshot available on {as_of.date()}")
    return max(available)


def positive_values(values: pd.Series, label: str) -> pd.Series:
    """Reject missing, infinite or non-positive inputs instead of filling them."""
    valid = values.map(isfinite) & (values > 0)
    if not valid.all():
        raise DataError(f"{label}: invalid or missing values for {list(values.index[~valid])}")
    return values


@dataclass(frozen=True)
class History:
    """Only observations available at the decision date, for eligible coins."""
    prices: pd.DataFrame
    caps: pd.Series

    def market_caps(self, coins) -> pd.Series:
        day = self.prices.index[-1].date()
        return positive_values(self.caps.reindex(coins), f"Market caps on {day}")

    def volatility(self, days: int) -> pd.Series:
        returns = self.prices.tail(days + 1).pct_change(fill_method=None)
        return returns.std(ddof=1)


@dataclass
class MarketData:
    prices: pd.DataFrame                 # close date x coin_id
    caps: pd.DataFrame                   # availability date x coin_id
    first_close: pd.Series               # first verified listing day by coin_id
    members: dict[pd.Timestamp, list[str]]  # complete universe per snapshot

    def close(self, day: pd.Timestamp, coins) -> pd.Series:
        row = self.prices.reindex(index=[day], columns=coins).iloc[0]
        return positive_values(row, f"Close on {day.date()}")

    def history(self, as_of: pd.Timestamp, n_prices: int) -> History:
        """A new listing must have n_prices consecutive daily closes."""
        members = self.members[latest_snapshot(self.members, as_of)]
        unknown = set(members) - set(self.first_close.index)
        if unknown:
            raise DataError(f"Missing asset metadata for {sorted(unknown)} on {as_of.date()}")
        days = pd.date_range(end=as_of, periods=n_prices, freq="D")
        eligible = sorted(coin for coin in members if self.first_close[coin] <= days[0])
        if not eligible:
            raise DataError(f"No eligible asset on {as_of.date()}")
        prices = self.prices.reindex(index=days, columns=eligible)
        for coin in eligible:
            positive_values(prices[coin], f"History of {coin}")
        caps = self.caps.reindex(index=[as_of], columns=eligible).iloc[0]
        return History(prices, caps)


class DataSource(ABC):
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    @abstractmethod
    def load(self, universe: dict, first_day: pd.Timestamp, end: pd.Timestamp,
             need_caps: bool, decision_dates: list[pd.Timestamp] | None = None) -> MarketData:
        """Load the entire period, including warm-up, before the daily loop."""
