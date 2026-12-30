"""Market data: daily prices and market caps, one column per coin."""

from dataclasses import dataclass

import pandas as pd

from crypto_backtest.exceptions import DataError


def check_positive(values: pd.Series, label: str) -> pd.Series:
    """Return the values, or raise a DataError if one is missing or not positive."""
    invalid = values.index[~(values > 0)]  # A missing value is not > 0 either.
    if len(invalid) > 0:
        raise DataError(f"{label}: missing or invalid value for {invalid[0]}")
    return values


@dataclass(frozen=True)
class History:
    """What a strategy is allowed to see: only data known at the decision date.

    prices: closing prices, one row per day and one column per coin
    caps:   last known market cap of each coin
    """

    prices: pd.DataFrame
    caps: pd.Series

    def market_caps(self) -> pd.Series:
        """Return the market cap of each coin."""
        return check_positive(self.caps, "Market cap")

    def volatility(self, days: int) -> pd.Series:
        """Return the standard deviation of the last daily returns of each coin."""
        returns = self.prices.tail(days + 1).pct_change().iloc[1:]
        return returns.std()

    def keep_largest(self, count: int) -> "History":
        """Return the same history, limited to the coins with the largest market caps."""
        largest = self.market_caps().nlargest(count).index.sort_values()
        return History(self.prices[largest], self.caps[largest])


@dataclass
class MarketData:
    """All the data of a backtest. Only the engine uses it.

    prices:      closing prices, one row per day and one column per coin
    caps:        market caps, same layout (empty if the strategy does not need them)
    first_close: listing date of each coin
    """

    prices: pd.DataFrame
    caps: pd.DataFrame
    first_close: pd.Series

    def close(self, day: pd.Timestamp, coins: pd.Index) -> pd.Series:
        """Return the closing prices of some coins on one day."""
        prices = self.prices.reindex(index=[day], columns=coins).iloc[0]
        return check_positive(prices, f"Close on {day.date()}")

    def history(self, last_day: pd.Timestamp, n_prices: int) -> History:
        """Return the data known on a day, for the coins with enough price history."""
        days = pd.date_range(end=last_day, periods=n_prices)
        eligible = sorted(self.first_close.index[self.first_close <= days[0]])
        if not eligible:
            raise DataError(f"No coin has {n_prices} closes on {last_day.date()}")
        prices = self.prices.reindex(index=days, columns=eligible)
        check_positive(prices.min(skipna=False), f"Prices before {last_day.date()}")
        caps = self.caps.reindex(index=[last_day], columns=eligible).iloc[0]
        return History(prices, caps)
