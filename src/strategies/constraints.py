from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from ..exceptions import ConfigError
from .registry import CONSTRAINTS, register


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
        # Proportional redistribution cannot allocate to a zero-weight asset.
        remaining = weights[weights > 0].copy()
        if len(remaining) * self.limit < 1 - 1e-12:
            raise ConfigError(f"Cannot invest 100% in {len(remaining)} positive-weight coins at {self.limit} each")

        result = weights.copy()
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
