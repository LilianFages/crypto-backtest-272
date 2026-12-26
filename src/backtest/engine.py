"""One public function. Only this module owns the calendar and event order."""

import pandas as pd

from ..config import Scenario
from ..exceptions import ConfigError
from .portfolio import Portfolio
from .result import BacktestResult

DAY = pd.Timedelta(days=1)


def rebalance_days(days: pd.DatetimeIndex, frequency: str) -> set:
    """Start included. Weekly = every seven days. Monthly = first day of each month."""
    if frequency == "daily":
        return set(days)
    if frequency == "weekly":
        return set(days[::7])
    if frequency == "monthly":
        return {days[0], *days[days.is_month_start]}
    raise ConfigError(f"Unknown frequency: {frequency}")


def run_backtest(config: dict) -> BacktestResult:
    """Build the scenario once, load the data once and simulate in date order."""
    scenario = Scenario.from_dict(config)
    days = pd.date_range(scenario.start, scenario.end, freq="D")
    schedule = rebalance_days(days, scenario.frequency)
    strategy = scenario.strategy
    n_prices = strategy.required_prices(scenario.min_history)
    first_day = scenario.start - n_prices * DAY
    decision_dates = sorted(day - DAY for day in schedule)
    data = scenario.source.load(
        scenario.universe, first_day, scenario.end, strategy.needs_caps, decision_dates
    )

    portfolio = Portfolio(scenario.initial_value, scenario.transaction_cost_bps)
    values, targets, effective, rebalancing = {}, {}, {}, {}

    for day in days:
        if day > scenario.start:
            held = portfolio.weights.index
            portfolio.mark_to_market(data.close(day - DAY, held), data.close(day, held))

        if day in schedule:
            history = data.history(day - DAY, n_prices)
            target = strategy.target_weights(history)
            data.close(day, target[target > 0].index)  # Execution price for invested assets.
            turnover, cost = portfolio.rebalance(target)
            rebalancing[day] = {"turnover": turnover, "cost": cost}
            targets[day] = target

        values[day] = portfolio.value
        effective[day] = portfolio.weights.copy()

    # Missing weights mean "not held". Prices and caps are never filled with zero.
    target_weights = pd.DataFrame(targets).T.fillna(0.0)
    effective_weights = pd.DataFrame(effective).T.reindex(columns=target_weights.columns).fillna(0.0)
    return BacktestResult(
        value=pd.Series(values, name="value"),
        target_weights=target_weights,
        effective_weights=effective_weights,
        risk_free_rate=scenario.risk_free_rate,
        rebalancing=pd.DataFrame.from_dict(rebalancing, orient="index"),
    )
