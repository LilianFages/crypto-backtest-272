"""A strategy combines a signal, a weighting and constraints."""

from dataclasses import dataclass, field
from math import isclose

import pandas as pd

from crypto_backtest.data.market import History
from crypto_backtest.exceptions import ConfigError
from crypto_backtest.strategies.constraints import Constraint
from crypto_backtest.strategies.registry import CONSTRAINTS, SIGNALS, WEIGHTINGS, create_rule
from crypto_backtest.strategies.signals import Signal
from crypto_backtest.strategies.weighting import Weighting


def check_weights(weights: pd.Series) -> None:
    """Raise an error if the weights are not long-only and fully invested."""
    if weights.isna().any() or (weights < 0).any() or not isclose(weights.sum(), 1):
        raise ConfigError("Weights must be positive and their sum must be 1")


@dataclass
class Strategy:
    """Choose the coins and their weights.

    signal:      gives a score to each coin
    top_n:       number of coins selected
    weighting:   splits the portfolio between them
    constraints: correct the weights, in order
    pool:        if given, only choose among this number of largest coins
    """

    signal: Signal
    top_n: int
    weighting: Weighting
    constraints: list[Constraint] = field(default_factory=list)
    pool: int | None = None

    def __post_init__(self):
        if self.top_n < 1:
            raise ConfigError("top_n must be at least 1")
        if self.pool is not None and self.pool < self.top_n:
            raise ConfigError("pool must be at least equal to top_n")

    @classmethod
    def from_dict(cls, config: dict) -> "Strategy":
        """Create a strategy from the names written in the configuration."""
        params = dict(config)
        params["signal"] = create_rule(SIGNALS, params["signal"])
        params["weighting"] = create_rule(WEIGHTINGS, params["weighting"])
        params["constraints"] = [create_rule(CONSTRAINTS, rule) for rule in params.get("constraints", [])]
        return cls(**params)

    @property
    def needs_caps(self) -> bool:
        """True if the strategy uses market caps."""
        return self.pool is not None or self.signal.needs_caps or self.weighting.needs_caps

    @property
    def days(self) -> int:
        """Number of daily returns needed."""
        return max(self.signal.days, self.weighting.days)

    def target_weights(self, history: History) -> pd.Series:
        """Return the weights to hold, using only the past."""
        if self.pool is not None:
            history = history.keep_largest(self.pool)
        scores = self.signal.score(history)
        coins = scores.nlargest(self.top_n).index
        weights = self.weighting.compute(history, coins)
        check_weights(weights)
        for constraint in self.constraints:
            weights = constraint.apply(weights)
            check_weights(weights)
        return weights
