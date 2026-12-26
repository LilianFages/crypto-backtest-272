"""Hand-calculated transaction costs and end-to-end net return checks."""

from pathlib import Path
from unittest import TestCase

import pandas as pd

from examples.quant import compare, cost_impact
from src import run_backtest
from src.backtest.portfolio import Portfolio
from src.exceptions import ConfigError


class TestPortfolioTransactions(TestCase):
    def test_initial_investment_preserves_base(self):
        portfolio = Portfolio(100, transaction_cost_bps=10)
        turnover, cost = portfolio.rebalance(pd.Series({"a": 0.5, "b": 0.5}))
        self.assertEqual((turnover, cost, portfolio.value), (0, 0, 100))

    def test_full_rotation_cost(self):
        portfolio = Portfolio(100, transaction_cost_bps=10)
        portfolio.rebalance(pd.Series({"a": 1.0}))
        turnover, cost = portfolio.rebalance(pd.Series({"b": 1.0}))
        self.assertAlmostEqual(turnover, 1)
        self.assertAlmostEqual(cost, 0.10)
        self.assertAlmostEqual(portfolio.value, 99.90)
        self.assertEqual(portfolio.weights.to_dict(), {"b": 1.0})

    def test_turnover_uses_drifted_weights_and_includes_exits(self):
        portfolio = Portfolio(100, transaction_cost_bps=10)
        portfolio.rebalance(pd.Series({"a": 0.5, "b": 0.5}))
        portfolio.mark_to_market(pd.Series({"a": 100, "b": 100}),
                                 pd.Series({"a": 120, "b": 100}))
        turnover, cost = portfolio.rebalance(pd.Series({"b": 0.5, "c": 0.5}))
        # Value is 110. Sell all 60 of A to buy 5 of B and 55 of C.
        self.assertAlmostEqual(turnover, 60 / 110)
        self.assertAlmostEqual(cost, 0.06)
        self.assertAlmostEqual(portfolio.value, 109.94)

    def test_unchanged_target_has_no_cost(self):
        portfolio = Portfolio(100, transaction_cost_bps=10)
        weights = pd.Series({"a": 0.6, "b": 0.4})
        portfolio.rebalance(weights)
        self.assertEqual(portfolio.rebalance(weights), (0, 0))


class TestNetBacktests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = {
            "directory": Path(__file__).resolve().parents[1] / "examples" / "data",
            "source": "csv", "frequency": "weekly",
            "start": "2026-03-01", "end": "2026-03-15",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        }
        cls.gross = compare(cls.config, days=3, top_n=2)
        cls.net = compare({**cls.config, "transaction_cost_bps": 10}, days=3, top_n=2)

    def test_net_costs_are_compounded_on_rebalance_days(self):
        for name, gross in self.gross.items():
            net = self.net[name]
            turnover = gross.rebalancing["turnover"].reindex(gross.value.index, fill_value=0)
            factor = 1 - 0.001 * turnover
            expected = (gross.value * factor.cumprod()).rename("value")
            pd.testing.assert_series_equal(net.value, expected, check_names=True)
            self.assertEqual(net.track_record.iloc[0], 100)
            self.assertLessEqual(net.metrics["total_return"], gross.metrics["total_return"])
            self.assertEqual(gross.total_cost, 0.0)

    def test_costs_do_not_change_target_weights_or_turnover(self):
        for name, gross in self.gross.items():
            net = self.net[name]
            pd.testing.assert_frame_equal(net.target_weights, gross.target_weights)
            pd.testing.assert_frame_equal(net.effective_weights, gross.effective_weights)
            pd.testing.assert_series_equal(net.rebalancing["turnover"], gross.rebalancing["turnover"])
            self.assertAlmostEqual(net.annualized_turnover, gross.annualized_turnover)

    def test_annualized_turnover_and_total_cost(self):
        result = self.net["market"]
        self.assertAlmostEqual(result.annualized_turnover,
                               result.rebalancing["turnover"].sum() * 365 / 14)
        self.assertAlmostEqual(result.total_cost, result.rebalancing["cost"].sum())
        self.assertGreater(result.total_cost, 0)

    def test_cost_table_agrees_with_results(self):
        impact = cost_impact(self.gross, self.net)
        self.assertEqual(impact.shape, (5, 5))
        self.assertTrue((impact.return_drag >= -1e-12).all())
        self.assertAlmostEqual(impact.loc["market", "total_cost"], self.net["market"].total_cost)

    def test_invalid_fee_raises_configuration_error(self):
        for fee in (-1, float("nan"), 10_000):
            config = {
                **self.config,
                "transaction_cost_bps": fee,
                "strategy": {"signal": {"name": "market_cap"}, "top_n": 2,
                             "weighting": {"name": "equal"}},
            }
            with self.subTest(fee=fee), self.assertRaises(ConfigError):
                run_backtest(config)
