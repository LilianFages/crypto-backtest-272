"""Portfolio: the only object that changes during the backtest."""

import pandas as pd


class Portfolio:
    """Value and weights of the portfolio on the current day."""

    def __init__(self, initial_value: float, transaction_cost_bps: float = 0.0):
        self.value = initial_value
        self.weights = pd.Series(dtype=float)
        self.cost_rate = transaction_cost_bps / 10_000  # 1 basis point = 0.01%.

    def update_value(self, old_prices: pd.Series, new_prices: pd.Series) -> None:
        """Apply the price moves of one day. The weights drift with the prices."""
        new_weights = self.weights * new_prices / old_prices
        growth = new_weights.sum()
        self.value = self.value * growth
        self.weights = new_weights / growth

    def rebalance(self, target: pd.Series) -> tuple[float, float]:
        """Trade to reach the target weights, and return the turnover and the cost.

        The turnover is the share of the portfolio that is sold and replaced. The cost covers
        both orders: 20 basis points = 0.10% for the sale and 0.10% for the purchase.
        The first investment is free, so that all the track records start at 100.
        """
        turnover = 0.0
        if not self.weights.empty:
            trades = target.sub(self.weights, fill_value=0)
            turnover = trades.abs().sum() / 2
        cost = self.value * turnover * self.cost_rate
        self.value = self.value - cost
        self.weights = target[target > 0]
        return turnover, cost
