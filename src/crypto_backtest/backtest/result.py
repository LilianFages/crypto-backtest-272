"""Result of a backtest: track record, weights, metrics and CSV export."""

from dataclasses import dataclass
from math import sqrt
from pathlib import Path

import pandas as pd

DAYS_PER_YEAR = 365  # Cryptocurrencies are traded every day.


@dataclass(repr=False)
class BacktestResult:
    """What run_backtest returns.

    value:             value of the portfolio, every day
    target_weights:    weights chosen by the strategy, on each rebalancing day
    effective_weights: weights really held, every day
    trades:            turnover and cost of each rebalancing
    risk_free_rate:    annual rate used in the Sharpe ratio
    """

    value: pd.Series
    target_weights: pd.DataFrame
    effective_weights: pd.DataFrame
    trades: pd.DataFrame
    risk_free_rate: float = 0.0

    @property
    def track_record(self) -> pd.Series:
        """Value of the portfolio, starting at 100."""
        return 100 * self.value / self.value.iloc[0]

    @property
    def drawdown(self) -> pd.Series:
        """Loss since the last highest value, every day."""
        return self.value / self.value.cummax() - 1

    @property
    def metrics(self) -> dict[str, float]:
        """Performance, risk and cost indicators."""
        returns = self.value.pct_change().dropna()
        years = len(returns) / DAYS_PER_YEAR
        growth = self.value.iloc[-1] / self.value.iloc[0]
        annual_volatility = returns.std() * sqrt(DAYS_PER_YEAR)
        daily_risk_free = (1 + self.risk_free_rate) ** (1 / DAYS_PER_YEAR) - 1
        annual_excess_return = (returns.mean() - daily_risk_free) * DAYS_PER_YEAR
        return {
            "total_return": growth - 1,
            "annualized_return": growth ** (1 / years) - 1,
            "annualized_volatility": annual_volatility,
            "sharpe": annual_excess_return / annual_volatility if annual_volatility > 0 else float("nan"),
            "max_drawdown": self.drawdown.min(),
            "annualized_turnover": self.trades["turnover"].sum() / years,
            "total_cost": self.trades["cost"].sum(),
        }

    def to_csv(self, directory: str | Path) -> None:
        """Save the result in CSV files."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        track_record = pd.DataFrame({"value": self.value, "base_100": self.track_record})
        track_record.to_csv(directory / "track_record.csv", index_label="date")
        self.target_weights.to_csv(directory / "target_weights.csv", index_label="date")
        self.effective_weights.to_csv(directory / "effective_weights.csv", index_label="date")
        self.trades.to_csv(directory / "trades.csv", index_label="date")
        pd.Series(self.metrics, name="value").to_csv(directory / "metrics.csv", index_label="metric")

    def __repr__(self) -> str:
        metrics = self.metrics
        return (
            f"Backtest from {self.value.index[0].date()} to {self.value.index[-1].date()}\n"
            f"  Final value (base 100) : {self.track_record.iloc[-1]:.2f}\n"
            f"  Total return           : {metrics['total_return']:.2%}\n"
            f"  Annualized return      : {metrics['annualized_return']:.2%}\n"
            f"  Annualized volatility  : {metrics['annualized_volatility']:.2%}\n"
            f"  Sharpe ratio           : {metrics['sharpe']:.2f}\n"
            f"  Max drawdown           : {metrics['max_drawdown']:.2%}\n"
            f"  Annualized turnover    : {metrics['annualized_turnover']:.0%}\n"
            f"  Transaction costs      : {metrics['total_cost']:.2f} "
            f"for {self.value.iloc[0]:g} invested"
        )
