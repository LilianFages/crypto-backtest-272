"""Turn the configuration dictionary into a validated scenario."""

from dataclasses import dataclass

import pandas as pd

from crypto_backtest.data import ApiSource, CsvSource, DataSource, Universe, build_universe
from crypto_backtest.exceptions import ConfigError
from crypto_backtest.strategies import Strategy

SOURCES = {"csv": CsvSource, "api": ApiSource}
FREQUENCIES = ["daily", "weekly", "monthly"]


@dataclass(frozen=True)
class Scenario:
    """Everything needed to run one backtest."""

    start: pd.Timestamp
    end: pd.Timestamp
    source: DataSource
    universe: Universe
    strategy: Strategy
    frequency: str
    min_history: int = 31  # Prices needed before a coin can be bought: 31 prices = 30 daily returns.
    initial_value: float = 100.0
    risk_free_rate: float = 0.0
    transaction_cost_bps: float = 0.0

    def __post_init__(self):
        if (self.end - self.start).days < 2:
            raise ConfigError("The backtest must last at least three days")
        if self.frequency not in FREQUENCIES:
            raise ConfigError(f"Unknown frequency {self.frequency!r}. Choose from {FREQUENCIES}")
        if self.min_history < 1:
            raise ConfigError("min_history must be at least 1")
        if self.initial_value <= 0:
            raise ConfigError("initial_value must be positive")
        if not 0 <= self.transaction_cost_bps < 10_000:
            raise ConfigError("transaction_cost_bps must be between 0 and 10000")

    @classmethod
    def from_dict(cls, config: dict) -> "Scenario":
        """Create a scenario from the dictionary written by the user."""
        params = dict(config)
        try:
            source_name = params["source"]
            if source_name not in SOURCES:
                raise ConfigError(f"Unknown source {source_name!r}. Choose from {list(SOURCES)}")
            params["source"] = SOURCES[source_name](params.pop("directory"))
            params["start"] = pd.to_datetime(params["start"], format="%Y-%m-%d")
            params["end"] = pd.to_datetime(params["end"], format="%Y-%m-%d")
            params["universe"] = build_universe(params["universe"])
            params["strategy"] = Strategy.from_dict(params["strategy"])
            return cls(**params)
        except KeyError as error:
            raise ConfigError(f"Missing parameter: {error}") from error
        except (AttributeError, TypeError, ValueError) as error:
            raise ConfigError(f"Invalid parameter: {error}") from error
