"""Common interface of the data sources."""

from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from crypto_backtest.data.market import MarketData
from crypto_backtest.data.universe import Universe


class DataSource(ABC):
    """Load the market data of a backtest from a folder or into a folder."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    @abstractmethod
    def load(self, universe: Universe, first_day: pd.Timestamp, start: pd.Timestamp,
             end: pd.Timestamp, need_caps: bool) -> MarketData:
        """Return the prices and market caps of the universe.

        :param universe: coins to load
        :param first_day: first price needed, before the start to compute the first signal
        :param start: first day of the backtest
        :param end: last day of the backtest
        :param need_caps: True if the strategy uses market caps
        """
