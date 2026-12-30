"""Weightings: they split the portfolio between the selected coins."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from crypto_backtest.data.market import History, check_positive
from crypto_backtest.exceptions import ConfigError
from crypto_backtest.strategies.registry import WEIGHTINGS, register


class Weighting(ABC):
    """Base class of the weightings."""

    days = 0            # Number of daily returns needed.
    needs_caps = False  # True if the weighting uses market caps.

    @abstractmethod
    def compute(self, history: History, coins: pd.Index) -> pd.Series:
        """Return the weight of each selected coin. The sum must be 1."""


@register(WEIGHTINGS, "equal")
class EqualWeight(Weighting):
    """Same weight for each coin."""

    def compute(self, history: History, coins: pd.Index) -> pd.Series:
        """Return 1 / number of coins."""
        return pd.Series(1 / len(coins), index=coins)


@register(WEIGHTINGS, "market_cap")
class MarketCapWeight(Weighting):
    """Weights proportional to the market caps."""

    needs_caps = True

    def compute(self, history: History, coins: pd.Index) -> pd.Series:
        """Return the market cap of each coin divided by the total."""
        caps = history.market_caps()[coins]
        return caps / caps.sum()


@register(WEIGHTINGS, "inverse_vol")
@dataclass
class InverseVolatility(Weighting):
    """Weights proportional to 1 / volatility: the calmest coins weigh more."""

    days: int = 30

    def __post_init__(self):
        if self.days < 2:
            raise ConfigError("inverse_vol needs at least 2 days")

    def compute(self, history: History, coins: pd.Index) -> pd.Series:
        """Return the inverse volatility of each coin divided by the total."""
        volatility = check_positive(history.volatility(self.days)[coins], "Volatility")
        inverse = 1 / volatility
        return inverse / inverse.sum()
