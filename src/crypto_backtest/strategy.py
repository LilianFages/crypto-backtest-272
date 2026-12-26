"""Compose the three decisions of a strategy independently of the calendar."""

from dataclasses import dataclass
from math import isclose, isfinite

import pandas as pd

from .data import History
from .exceptions import ConfigError, DataError
from .rules import CONSTRAINTS, SIGNALS, WEIGHTINGS, Constraint, Signal, Weighting


def build_rule(registry: dict, spec: dict):
    params = spec.copy()
    name = params.pop("name")
    if name not in registry:
        raise ConfigError(f"Unknown rule {name!r}. Choose from {list(registry)}")
    return registry[name](**params)


@dataclass
class Strategy:
    top_n: int
    signal: Signal
    weighting: Weighting
    constraints: list[Constraint]

    @classmethod
    def from_config(cls, spec: dict):
        if type(spec["top_n"]) is not int or spec["top_n"] < 1:
            raise ConfigError("top_n must be a positive integer")
        if set(spec) - {"top_n", "signal", "weighting", "constraints"}:
            raise ConfigError("Unknown strategy option")
        return cls(
            top_n=spec["top_n"],
            signal=build_rule(SIGNALS, spec["signal"]),
            weighting=build_rule(WEIGHTINGS, spec["weighting"]),
            constraints=[build_rule(CONSTRAINTS, c) for c in spec.get("constraints", [])],
        )

    @property
    def needs_caps(self) -> bool:
        return self.signal.needs_caps or self.weighting.needs_caps

    def required_prices(self, minimum: int) -> int:
        # L daily returns require L + 1 consecutive prices.
        return max(minimum, self.signal.days + 1, self.weighting.days + 1)

    def target_weights(self, history: History) -> pd.Series:
        scores = self.signal.score(history)
        if not scores.index.is_unique or set(scores.index) != set(history.prices.columns):
            raise DataError("Expected one score per eligible coin")
        if not scores.map(isfinite).all():
            raise DataError("A score is missing or infinite")
        # Alphabetical tie-break, also when the input columns are reordered.
        selected = scores.sort_index().nlargest(self.top_n).index
        weights = self.weighting.compute(history, selected)
        for constraint in self.constraints:
            weights = constraint.apply(weights)
        if (not weights.index.is_unique or set(weights.index) != set(selected)
                or not weights.map(isfinite).all()
                or (weights < 0).any() or not isclose(weights.sum(), 1)):
            raise ConfigError("Expected long-only weights summing to one on the selection")
        return weights
