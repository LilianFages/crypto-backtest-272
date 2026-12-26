"""The only mutable investment state. No rules and no data access here."""

import pandas as pd


class Portfolio:
    def __init__(self, initial_value: float):
        self.value = initial_value
        self.weights = pd.Series(dtype=float)

    def mark_to_market(self, previous: pd.Series, current: pd.Series) -> None:
        """Value yesterday's holdings, then let weights drift with relative prices."""
        grown = self.weights * (current / previous)
        growth = grown.sum()
        self.value *= growth
        self.weights = grown / growth

    def rebalance(self, target: pd.Series) -> None:
        """Trading is frictionless and fractional in this first model."""
        self.weights = target.copy()
