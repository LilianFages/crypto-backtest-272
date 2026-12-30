"""Portfolio, engine and results, checked with values computed by hand."""

import shutil
import tempfile
import unittest
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

import pandas as pd

from crypto_backtest import BacktestResult, run_backtest
from crypto_backtest.backtest import Portfolio
from crypto_backtest.backtest.engine import rebalancing_days
from crypto_backtest.config import Scenario
from crypto_backtest.exceptions import ConfigError, DataError
from crypto_backtest.strategies.signals import Momentum
from tests import DATA, make_config


class TestPortfolio(unittest.TestCase):
    def setUp(self):
        self.portfolio = Portfolio(100, transaction_cost_bps=10)

    def test_first_investment_is_free(self):
        self.assertEqual(self.portfolio.rebalance(pd.Series({"a": 1.0})), (0, 0))
        self.assertEqual(self.portfolio.value, 100)

    def test_full_rotation(self):
        self.portfolio.rebalance(pd.Series({"a": 1.0}))
        turnover, cost = self.portfolio.rebalance(pd.Series({"b": 1.0}))
        self.assertAlmostEqual(turnover, 1)
        self.assertAlmostEqual(cost, 0.10)
        self.assertAlmostEqual(self.portfolio.value, 99.90)

    def test_weights_drift_before_the_trade(self):
        self.portfolio.rebalance(pd.Series({"a": 0.5, "b": 0.5}))
        self.portfolio.update_value(pd.Series({"a": 100, "b": 100}), pd.Series({"a": 120, "b": 100}))
        self.assertAlmostEqual(self.portfolio.value, 110)
        self.assertAlmostEqual(self.portfolio.weights["a"], 60 / 110)
        # Sell the 60 of a. Buy 5 of b and 55 of c.
        turnover, cost = self.portfolio.rebalance(pd.Series({"b": 0.5, "c": 0.5}))
        self.assertAlmostEqual(turnover, 60 / 110)
        self.assertAlmostEqual(cost, 0.06)


class TestEngine(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(shutil.copytree(DATA, Path(temporary.name) / "data"))
        self.config = {**make_config(), "directory": self.directory, "transaction_cost_bps": 0}

    def change_value(self, filename, day, coin, value):
        """Modify one line of a CSV file. None removes the line."""
        path = self.directory / filename
        table = pd.read_csv(path)
        line = (table.iloc[:, 0] == day) & (table["coin_id"] == coin)
        self.assertEqual(line.sum(), 1)
        if value is None:
            table = table[~line]
        else:
            table.loc[line, table.columns[2]] = value
        table.to_csv(path, index=False)

    def test_rebalancing_days(self):
        days = pd.date_range("2026-01-30", "2026-03-02")
        self.assertEqual(len(rebalancing_days(days, "daily")), len(days))
        self.assertEqual([day.day for day in rebalancing_days(days, "weekly")], [30, 6, 13, 20, 27])
        self.assertEqual([day.day for day in rebalancing_days(days, "monthly")], [30, 1, 1])

    def test_first_days(self):
        result = run_backtest(self.config)
        self.assertEqual(len(result.effective_weights), 15)
        self.assertEqual(len(result.target_weights), 3)
        self.assertAlmostEqual(result.value.iloc[1], 105)
        self.assertAlmostEqual(result.effective_weights.iloc[1]["coin_a"], 55 / 105)
        self.assertAlmostEqual(result.value.iloc[2], 99.5)

    def test_transaction_costs_reduce_the_value(self):
        without_cost = run_backtest(self.config)
        with_cost = run_backtest({**self.config, "transaction_cost_bps": 20})
        factors = 1 - 0.002 * without_cost.trades["turnover"]
        self.assertAlmostEqual(with_cost.value.iloc[-1], without_cost.value.iloc[-1] * factors.prod())
        self.assertGreater(with_cost.metrics["total_cost"], 0)

    def test_decision_does_not_use_the_prices_of_the_day(self):
        self.config["strategy"] = {"signal": {"name": "momentum", "days": 2}, "top_n": 1,
                                   "weighting": {"name": "equal"}}
        before = run_backtest(self.config)
        self.change_value("prices.csv", "2026-03-01", "coin_b", 500)
        after = run_backtest(self.config)
        pd.testing.assert_series_equal(before.target_weights.iloc[0], after.target_weights.iloc[0])

    def test_future_market_cap_does_not_change_the_past(self):
        before = run_backtest(self.config)
        self.change_value("caps.csv", "2026-03-08", "coin_a", 9e12)
        after = run_backtest(self.config)
        pd.testing.assert_frame_equal(before.target_weights.iloc[:2], after.target_weights.iloc[:2])

    def test_new_coin_needs_enough_history(self):
        # coin_d is listed on March 4. Its third close is known for the decision of March 7.
        weights = run_backtest({**self.config, "frequency": "daily"}).target_weights["coin_d"]
        self.assertEqual(weights["2026-03-06"], 0)
        self.assertGreater(weights["2026-03-07"], 0)

    def test_default_history_is_the_same_for_all_the_strategies(self):
        # The 30 returns of the momentum need 31 prices.
        self.assertEqual(Scenario.min_history, Momentum().days + 1)

    def test_missing_price_is_an_error(self):
        self.change_value("prices.csv", "2026-03-02", "coin_a", None)
        with self.assertRaisesRegex(DataError, "2026-03-02"):
            run_backtest(self.config)

    def test_invalid_configurations(self):
        for change in [{"frequency": "hourly"}, {"source": "excel"}, {"initial_value": -1},
                       {"end": "2026-03-02"}, {"start": "tomorrow"}, {"transaction_cost_bps": -5},
                       {"universe": {}}, {"universe": {"coins": []}}, {"unknown": 1}]:
            with self.subTest(change=change), self.assertRaises(ConfigError):
                run_backtest({**self.config, **change})
        del self.config["strategy"]
        with self.assertRaisesRegex(ConfigError, "strategy"):
            run_backtest(self.config)


class TestResult(unittest.TestCase):
    def setUp(self):
        self.result = BacktestResult(
            value=pd.Series([200, 220, 198, 201.96], index=pd.date_range("2026-03-01", periods=4)),
            target_weights=pd.DataFrame({"a": [1.0]}),
            effective_weights=pd.DataFrame({"a": [1.0] * 4}),
            trades=pd.DataFrame({"turnover": [0.0, 0.5], "cost": [0.0, 0.2]}),
            risk_free_rate=0.04,
        )

    def test_metrics(self):
        returns = [0.10, -0.10, 0.02]
        daily_risk_free = 1.04 ** (1 / 365) - 1
        metrics = self.result.metrics
        self.assertEqual(self.result.track_record.iloc[0], 100)
        self.assertAlmostEqual(metrics["total_return"], 0.0098)
        self.assertAlmostEqual(metrics["annualized_return"], 1.0098 ** (365 / 3) - 1)
        self.assertAlmostEqual(metrics["annualized_volatility"], stdev(returns) * sqrt(365))
        sharpe = (mean(returns) - daily_risk_free) / stdev(returns) * sqrt(365)
        self.assertAlmostEqual(metrics["sharpe"], sharpe)
        self.assertAlmostEqual(metrics["max_drawdown"], -0.10)
        self.assertAlmostEqual(metrics["annualized_turnover"], 0.5 * 365 / 3)
        self.assertAlmostEqual(metrics["total_cost"], 0.2)

    def test_display_and_export(self):
        self.assertIn("Sharpe ratio", str(self.result))
        with tempfile.TemporaryDirectory() as directory:
            self.result.to_csv(directory)
            files = {path.name for path in Path(directory).iterdir()}
        self.assertEqual(files, {"track_record.csv", "target_weights.csv", "effective_weights.csv",
                                 "trades.csv", "metrics.csv"})


if __name__ == "__main__":
    unittest.main()
