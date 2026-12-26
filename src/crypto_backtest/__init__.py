"""Public entry point for the backtest."""

from .backtest import run_backtest
from .result import BacktestResult

__all__ = ["run_backtest", "BacktestResult"]
