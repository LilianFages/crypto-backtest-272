"""Small independent rules. A higher score always wins."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from .data import History, positive_values
from .exceptions import ConfigError

SIGNALS = {}
WEIGHTINGS = {}
CONSTRAINTS = {}


def register(registry: dict, name: str):
    """Connect a configuration name to a class, as in the S4 EOD exercise."""
    def decorator(cls):
        if name in registry:
            raise ConfigError(f"Duplicate rule: {name}")
        registry[name] = cls
        return cls
    return decorator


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


class Weighting(ABC):
    days = 0
    needs_caps = False

    @abstractmethod
    def compute(self, history: History, selected: pd.Index) -> pd.Series:
        """Return weights on the selected coins only."""


@register(WEIGHTINGS, "equal")
class EqualWeight(Weighting):
    def compute(self, history, selected):
        return pd.Series(1 / len(selected), index=selected)


@register(WEIGHTINGS, "market_cap")
class MarketCapWeight(Weighting):
    needs_caps = True

    def compute(self, history, selected):
        caps = history.market_caps(selected)
        return caps / caps.sum()


@register(WEIGHTINGS, "inverse_vol")
@dataclass
class InverseVolatility(Weighting):
    days: int = 30

    def __post_init__(self):
        if type(self.days) is not int or self.days < 2:
            raise ConfigError("InverseVolatility requires at least 2 daily return(s)")

    def compute(self, history, selected):
        vol = history.volatility(self.days).loc[selected]
        inverse = 1 / positive_values(vol, "Volatility")
        return inverse / inverse.sum()


class Constraint(ABC):
    @abstractmethod
    def apply(self, weights: pd.Series) -> pd.Series:
        """Transform target weights before the trade."""


@register(CONSTRAINTS, "max_weight")
@dataclass
class MaxWeight(Constraint):
    limit: float

    def __post_init__(self):
        if not 0 < self.limit <= 1:
            raise ConfigError("max_weight must be in (0, 1]")

    def apply(self, weights):
        """Freeze capped assets, then allocate the remaining budget proportionally."""
        if len(weights) * self.limit < 1 - 1e-12:
            raise ConfigError(f"Cannot invest 100% in {len(weights)} coins at {self.limit} each")

        result = weights.copy()
        remaining = weights.copy()
        budget = 1.0
        while not remaining.empty:
            proposed = remaining / remaining.sum() * budget
            above = proposed > self.limit
            if not above.any():
                result.loc[remaining.index] = proposed
                break
            capped = proposed[above].index
            result.loc[capped] = self.limit
            budget -= len(capped) * self.limit
            remaining = remaining.drop(capped)
        return result
