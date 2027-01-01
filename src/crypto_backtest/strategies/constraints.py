"""Constraints: they correct the weights before the trade."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from crypto_backtest.exceptions import ConfigError
from crypto_backtest.strategies.registry import CONSTRAINTS, register


class Constraint(ABC):
    """Base class of the constraints."""

    @abstractmethod
    def apply(self, weights: pd.Series) -> pd.Series:
        """Return the corrected weights. The sum must still be 1."""


@register(CONSTRAINTS, "max_weight")
@dataclass
class MaxWeight(Constraint):
    """Maximum weight per coin."""

    limit: float

    def __post_init__(self):
        if not 0 < self.limit <= 1:
            raise ConfigError("max_weight must be between 0 and 1")

    def apply(self, weights: pd.Series) -> pd.Series:
        """Cap the largest weights and share the excess between the other coins.

        Sharing the excess can push another coin above the limit, hence the loop.
        """
        if len(weights) * self.limit < 1:
            raise ConfigError(f"{len(weights)} coins at {self.limit:.0%} maximum cannot reach 100%")
        capped = pd.Series(dtype=float)
        free = weights
        while (free > self.limit).any():
            too_large = free.index[free > self.limit]
            capped = pd.concat([capped, pd.Series(self.limit, index=too_large)])
            free = free.drop(too_large)
            if not free.empty:
                free = free / free.sum() * (1 - capped.sum())
        return pd.concat([capped, free])[weights.index]
