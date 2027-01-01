"""Exceptions raised by the crypto_backtest package."""


class BacktestError(Exception):
    """Base exception of the package. Catch it to handle any backtest error."""


class ConfigError(BacktestError):
    """Raised when the configuration is invalid."""


class DataError(BacktestError):
    """Raised when a price, a market cap or a coin is missing or invalid."""


class ApiError(DataError):
    """Raised when Binance or CoinGecko does not answer."""


class RateLimitError(ApiError):
    """Raised when CoinGecko refuses a request because of its call limit."""


class BiasWarning(UserWarning):
    """Shown when the universe was only known after the start of the backtest."""
