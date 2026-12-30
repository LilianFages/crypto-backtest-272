"""Signals: they give a score to each coin. The best scores are selected."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from crypto_backtest.data.market import History
from crypto_backtest.exceptions import ConfigError
from crypto_backtest.strategies.registry import SIGNALS, register


class Signal(ABC):
    """Base class of the signals."""

    days = 0            # Number of daily returns needed.
    needs_caps = False  # True if the signal uses market caps.

    @abstractmethod
    def score(self, history: History) -> pd.Series:
        """Return one score per coin. The highest is the best."""


@register(SIGNALS, "market_cap")
class MarketCapSignal(Signal):
    """Prefer the largest coins."""

    needs_caps = True

    def score(self, history: History) -> pd.Series:
        """Return the market caps."""
        return history.market_caps()


@register(SIGNALS, "momentum")
@dataclass
class Momentum(Signal):
    """Prefer the coins that rose the most over the last days."""

    days: int = 30

    def __post_init__(self):
        if self.days < 1:
            raise ConfigError("momentum needs at least 1 day")

    def score(self, history: History) -> pd.Series:
        """Return the performance over the period."""
        prices = history.prices
        return prices.iloc[-1] / prices.iloc[-1 - self.days] - 1


@register(SIGNALS, "low_vol")
@dataclass
class LowVolatility(Signal):
    """Prefer the coins with the lowest volatility over the last days."""

    days: int = 30

    def __post_init__(self):
        if self.days < 2:
            raise ConfigError("low_vol needs at least 2 days")

    def score(self, history: History) -> pd.Series:
        """Return minus the volatility, so that the calmest coin has the best score."""
        return -history.volatility(self.days)
