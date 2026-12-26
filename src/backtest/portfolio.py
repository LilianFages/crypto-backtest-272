"""The only mutable investment state. No rules and no data access here."""

import pandas as pd


class Portfolio:
    def __init__(self, initial_value: float, transaction_cost_bps: float = 0.0):
        self.value = initial_value
        self.weights = pd.Series(dtype=float)
        self.cost_rate = transaction_cost_bps / 10_000

    def mark_to_market(self, previous: pd.Series, current: pd.Series) -> None:
        """Value yesterday's holdings, then let weights drift with relative prices."""
        grown = self.weights * (current / previous)
        growth = grown.sum()
        self.value *= growth
        self.weights = grown / growth

    def rebalance(self, target: pd.Series) -> tuple[float, float]:
        """Return one-way turnover and modelled costs. Initial allocation is free."""
        turnover = 0.0
        if not self.weights.empty:
            turnover = float(target.sub(self.weights, fill_value=0).abs().sum() / 2)
        cost = self.value * self.cost_rate * turnover
        self.value -= cost
        self.weights = target[target > 0].copy()  # A zero weight is not a holding.
        return turnover, cost
