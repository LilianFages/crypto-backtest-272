"""Convert the public dictionary into validated objects, once per scenario."""

from dataclasses import dataclass
from math import isfinite

import pandas as pd

from .data.api_source import ApiSource
from .data.csv_source import CsvSource
from .data.market import DataSource
from .exceptions import ConfigError
from .strategies.strategy import Strategy

SOURCES = {"csv": CsvSource, "api": ApiSource}


@dataclass(frozen=True)
class Scenario:
    start: pd.Timestamp
    end: pd.Timestamp
    source: DataSource
    universe: dict
    strategy: Strategy
    frequency: str
    min_history: int = 30
    initial_value: float = 100.0
    risk_free_rate: float = 0.0

    @classmethod
    def from_dict(cls, config: dict):
        try:
            params = config.copy()
            for field in ("start", "end"):
                params[field] = pd.to_datetime(params[field], format="%Y-%m-%d")
            source = params["source"]
            if source not in SOURCES:
                raise ConfigError(f"Source {source!r} unavailable. Installed: {list(SOURCES)}")
            params["source"] = SOURCES[source](params.pop("directory"))
            params["strategy"] = Strategy.from_config(params["strategy"])
            return cls(**params)
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            raise ConfigError(f"Invalid scenario: {error}") from error

    def __post_init__(self):
        if pd.isna(self.start) or pd.isna(self.end) or (self.end - self.start).days < 2:
            raise ConfigError("Need at least three dates for sample volatility")
        if not isfinite(self.initial_value) or self.initial_value <= 0:
            raise ConfigError("initial_value must be positive")
        if not isfinite(self.risk_free_rate) or self.risk_free_rate <= -1:
            raise ConfigError("risk_free_rate must exceed -1")
        if type(self.min_history) is not int or self.min_history < 1:
            raise ConfigError("min_history must be a positive number of closes")
        if set(self.universe) == {"coins"}:
            coins = self.universe["coins"]
            if not isinstance(coins, list) or not coins or len(set(coins)) != len(coins):
                raise ConfigError("Provide a non-empty list of distinct coins")
        elif set(self.universe) != {"theme"} or not self.universe["theme"]:
            raise ConfigError("Specify either coins or one theme")
