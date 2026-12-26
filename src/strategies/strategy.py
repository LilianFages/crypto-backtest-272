"""Compose the three decisions of a strategy independently of the calendar."""

from dataclasses import dataclass
from math import isclose, isfinite

import pandas as pd

from ..data.market import History
from ..exceptions import ConfigError, DataError
from .constraints import Constraint
from .registry import CONSTRAINTS, SIGNALS, WEIGHTINGS, build_rule
from .signals import Signal
from .weighting import Weighting


def _finite_numeric(values: pd.Series) -> bool:
    return (pd.api.types.is_numeric_dtype(values)
            and not pd.api.types.is_complex_dtype(values)
            and not values.isna().any()
            and values.map(isfinite).all())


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

    @staticmethod
    def _check_weights(weights: pd.Series, selected: pd.Index) -> None:
        if (not isinstance(weights, pd.Series) or not weights.index.is_unique
                or set(weights.index) != set(selected) or not _finite_numeric(weights)
                or (weights < 0).any() or not isclose(weights.sum(), 1)):
            raise ConfigError("Expected long-only weights summing to one on the selection")

    def target_weights(self, history: History) -> pd.Series:
        scores = self.signal.score(history)
        if (not isinstance(scores, pd.Series) or not scores.index.is_unique
                or set(scores.index) != set(history.prices.columns)):
            raise DataError("Expected one score per eligible coin")
        if not _finite_numeric(scores):
            raise DataError("Scores must be finite numeric values")

        # Alphabetical tie-break, also when the input columns are reordered.
        selected = scores.sort_index().nlargest(self.top_n).index
        weights = self.weighting.compute(history, selected)
        self._check_weights(weights, selected)
        for constraint in self.constraints:
            weights = constraint.apply(weights)
            self._check_weights(weights, selected)
        return weights
