"""Backtest engine: it follows the calendar and calls the other objects."""

import pandas as pd

from crypto_backtest.backtest.portfolio import Portfolio
from crypto_backtest.backtest.result import BacktestResult
from crypto_backtest.config import Scenario

DAY = pd.Timedelta(days=1)


def rebalancing_days(days: pd.DatetimeIndex, frequency: str) -> pd.DatetimeIndex:
    """Return the days on which the portfolio is rebalanced. The first day is always included."""
    if frequency == "daily":
        return days
    if frequency == "weekly":
        return days[::7]
    return days[days.is_month_start | (days == days[0])]


def run_backtest(config: dict) -> BacktestResult:
    """Run a backtest.

    On a rebalancing day, the strategy only uses the data of the day before. The trade is
    done at the closing price of the day.

    :param config: dictionary described in the README
    :return: track record, weights and metrics
    """
    scenario = Scenario.from_dict(config)
    strategy = scenario.strategy
    days = pd.date_range(scenario.start, scenario.end)

    # Same rule for all the coins. A signal on more than 30 days needs more prices.
    n_prices = max(scenario.min_history, strategy.days + 1)
    first_day = scenario.start - n_prices * DAY
    data = scenario.source.load(scenario.universe, first_day, scenario.start, scenario.end,
                                strategy.needs_caps)

    portfolio = Portfolio(scenario.initial_value, scenario.transaction_cost_bps)
    values, daily_weights, target_weights, trades = {}, {}, {}, {}
    trading_days = rebalancing_days(days, scenario.frequency)

    for day in days:
        if day > scenario.start:
            coins = portfolio.weights.index
            portfolio.update_value(data.close(day - DAY, coins), data.close(day, coins))

        if day in trading_days:
            history = data.history(day - DAY, n_prices)
            target = strategy.target_weights(history)
            turnover, cost = portfolio.rebalance(target)
            target_weights[day] = target
            trades[day] = {"turnover": turnover, "cost": cost}

        values[day] = portfolio.value
        daily_weights[day] = portfolio.weights

    return BacktestResult(
        value=pd.Series(values),
        target_weights=pd.DataFrame(target_weights).T.fillna(0),
        effective_weights=pd.DataFrame(daily_weights).T.fillna(0),
        trades=pd.DataFrame(trades).T,
        risk_free_rate=scenario.risk_free_rate,
    )
