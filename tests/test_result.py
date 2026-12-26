from math import isnan, sqrt
from statistics import mean, stdev
from unittest import TestCase

import pandas as pd

from crypto_backtest.backtest.result import BacktestResult


class TestResult(TestCase):
    def test_metrics_and_effective_risk_free_rate(self):
        returns = [0.10, -0.10, 0.02]
        values = pd.Series([100, 110, 99, 100.98])
        result = BacktestResult(values, pd.DataFrame(), pd.DataFrame(), 0.04)
        stats = result.metrics
        daily_rf = 1.04 ** (1 / 365) - 1
        self.assertAlmostEqual(stats["total_return"], 0.0098)
        self.assertAlmostEqual(stats["annualized_return"], 1.0098 ** (365 / 3) - 1)
        self.assertAlmostEqual(stats["annualized_volatility"], stdev(returns) * sqrt(365))
        self.assertAlmostEqual(stats["sharpe"], sqrt(365) * (mean(returns) - daily_rf) / stdev(returns))
        self.assertAlmostEqual(stats["max_drawdown"], -0.10)

    def test_flat_curve_has_no_defined_sharpe(self):
        values = pd.Series([100, 100, 100])
        result = BacktestResult(values, pd.DataFrame(), pd.DataFrame())
        self.assertTrue(isnan(result.metrics["sharpe"]))
        self.assertEqual(result.metrics["max_drawdown"], 0)
