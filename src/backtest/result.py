"""Daily results, performance statistics and file export."""

from dataclasses import dataclass, field
from math import sqrt
from pathlib import Path

import pandas as pd


@dataclass
class BacktestResult:
    value: pd.Series
    target_weights: pd.DataFrame
    effective_weights: pd.DataFrame
    risk_free_rate: float = 0.0
    rebalancing: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["turnover", "cost"]))

    @property
    def track_record(self) -> pd.Series:
        return (100 * self.value / self.value.iloc[0]).rename("base_100")

    @property
    def annualized_turnover(self) -> float:
        """One-way turnover per year, excluding the initial investment."""
        return float(self.rebalancing["turnover"].sum() * 365 / (len(self.value) - 1))

    @property
    def total_cost(self) -> float:
        return float(self.rebalancing["cost"].sum())

    @property
    def metrics(self) -> dict[str, float]:
        """Daily simple returns, 365 calendar days, annual effective risk-free rate."""
        returns = self.value.pct_change(fill_method=None).iloc[1:]
        growth = self.value.iloc[-1] / self.value.iloc[0]
        rf_daily = (1 + self.risk_free_rate) ** (1 / 365) - 1
        sigma = returns.std(ddof=1)
        sharpe = sqrt(365) * (returns.mean() - rf_daily) / sigma if sigma > 1e-14 else float("nan")
        return {
            "total_return": growth - 1,
            "annualized_return": growth ** (365 / len(returns)) - 1,
            "annualized_volatility": sigma * sqrt(365),
            "sharpe": sharpe,
            "max_drawdown": (self.value / self.value.cummax() - 1).min(),
        }

    def to_csv(self, directory: str | Path) -> None:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        daily = pd.concat([self.value, self.track_record], axis=1)
        daily.to_csv(path / "track_record.csv", index_label="date")
        self.target_weights.to_csv(path / "target_weights.csv", index_label="date")
        self.effective_weights.to_csv(path / "effective_weights.csv", index_label="date")
        pd.Series(self.metrics, name="value").to_csv(path / "metrics.csv", index_label="metric")
        self.rebalancing.to_csv(path / "rebalancing.csv", index_label="date")

    def __str__(self):
        stats = self.metrics
        return (
            f"{self.value.index[0].date()} to {self.value.index[-1].date()} | "
            f"{len(self.target_weights)} allocations | Base 100: {self.track_record.iloc[-1]:.2f}\n"
            f"Total: {stats['total_return']:.2%} | Annualized: {stats['annualized_return']:.2%} | "
            f"Vol: {stats['annualized_volatility']:.2%} | Sharpe: {stats['sharpe']:.2f} | "
            f"Max drawdown: {stats['max_drawdown']:.2%}\n"
            f"Annualized turnover: {self.annualized_turnover:.2%} | Costs paid: {self.total_cost:.4f}"
        )
