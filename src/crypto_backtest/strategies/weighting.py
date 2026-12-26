from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from ..data.market import History, positive_values
from ..exceptions import ConfigError
from .registry import WEIGHTINGS, register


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
