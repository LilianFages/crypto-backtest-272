class BacktestError(Exception):
    """Base error for a backtest."""


class ConfigError(BacktestError):
    """The scenario is invalid or cannot be invested as requested."""


class DataError(BacktestError):
    """An observation is missing, ambiguous or invalid."""
