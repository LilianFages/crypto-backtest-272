from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from ..data.market import History
from ..exceptions import ConfigError
from .registry import SIGNALS, register


class Signal(ABC):
    days = 0
    needs_caps = False

    @abstractmethod
    def score(self, history: History) -> pd.Series:
        """Return one score per eligible coin."""


@register(SIGNALS, "market_cap")
class MarketCapSignal(Signal):
    needs_caps = True

    def score(self, history):
        return history.market_caps(history.prices.columns)


@register(SIGNALS, "momentum")
@dataclass
class Momentum(Signal):
    days: int = 30

    def __post_init__(self):
        if type(self.days) is not int or self.days < 1:
            raise ConfigError("Momentum requires at least 1 daily return(s)")

    def score(self, history):
        prices = history.prices
        return prices.iloc[-1] / prices.iloc[-self.days - 1] - 1


@register(SIGNALS, "low_vol")
@dataclass
class LowVolatility(Signal):
    days: int = 30

    def __post_init__(self):
        if type(self.days) is not int or self.days < 2:
            raise ConfigError("LowVolatility requires at least 2 daily return(s)")

    def score(self, history):
        return -history.volatility(self.days)
