"""Public entry point for the backtest."""

from .backtest.engine import run_backtest
from .backtest.result import BacktestResult

__all__ = ["run_backtest", "BacktestResult"]
