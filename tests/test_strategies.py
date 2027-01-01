"""Signals, weightings, constraints and their combination."""

import unittest

import pandas as pd

from crypto_backtest.data import History
from crypto_backtest.exceptions import ConfigError, DataError
from crypto_backtest.strategies import SIGNALS, Signal, Strategy, register
from crypto_backtest.strategies.constraints import MaxWeight
from crypto_backtest.strategies.signals import LowVolatility, MarketCapSignal, Momentum
from crypto_backtest.strategies.weighting import EqualWeight, InverseVolatility, MarketCapWeight


class TestRules(unittest.TestCase):
    def setUp(self):
        # Returns of a: +10%, -10%. Returns of b: +5%, 0%. The volatility of a is 4 times higher.
        prices = pd.DataFrame({"a": [100, 110, 99], "b": [100, 105, 105]})
        self.history = History(prices, pd.Series({"a": 300.0, "b": 100.0}))
        self.coins = prices.columns

    def test_signals(self):
        momentum = Momentum(days=2).score(self.history)
        self.assertAlmostEqual(momentum["a"], -0.01)
        self.assertAlmostEqual(momentum["b"], 0.05)
        self.assertEqual(LowVolatility(days=2).score(self.history).idxmax(), "b")
        self.assertEqual(MarketCapSignal().score(self.history).idxmax(), "a")

    def test_weightings(self):
        for weighting, expected in [(EqualWeight(), 0.5), (MarketCapWeight(), 0.75),
                                    (InverseVolatility(days=2), 0.2)]:
            weights = weighting.compute(self.history, self.coins)
            self.assertAlmostEqual(weights["a"], expected)
            self.assertAlmostEqual(weights.sum(), 1)

    def test_missing_market_cap_is_an_error(self):
        self.history.caps["b"] = float("nan")
        with self.assertRaises(DataError):
            MarketCapSignal().score(self.history)

    def test_max_weight_shares_the_excess(self):
        weights = MaxWeight(0.5).apply(pd.Series({"a": 0.80, "b": 0.15, "c": 0.05}))
        for coin, expected in {"a": 0.5, "b": 0.375, "c": 0.125}.items():
            self.assertAlmostEqual(weights[coin], expected)

    def test_max_weight_can_cap_a_second_coin(self):
        weights = MaxWeight(0.4).apply(pd.Series({"a": 0.80, "b": 0.18, "c": 0.02}))
        for coin, expected in {"a": 0.4, "b": 0.4, "c": 0.2}.items():
            self.assertAlmostEqual(weights[coin], expected)

    def test_impossible_max_weight_is_an_error(self):
        with self.assertRaises(ConfigError):
            MaxWeight(0.3).apply(pd.Series({"a": 0.5, "b": 0.3, "c": 0.2}))


class TestStrategy(unittest.TestCase):
    def setUp(self):
        prices = pd.DataFrame({"big": [100, 90], "mid": [100, 101], "small": [100, 300]})
        self.history = History(prices, pd.Series({"big": 3.0, "mid": 2.0, "small": 1.0}))
        self.config = {"signal": {"name": "momentum", "days": 1}, "top_n": 1,
                       "weighting": {"name": "equal"}}

    def test_best_score_is_selected(self):
        weights = Strategy.from_dict(self.config).target_weights(self.history)
        self.assertEqual(weights.to_dict(), {"small": 1})

    def test_pool_limits_the_choice_to_the_largest_coins(self):
        strategy = Strategy.from_dict({**self.config, "pool": 2})
        self.assertTrue(strategy.needs_caps)
        self.assertEqual(strategy.target_weights(self.history).to_dict(), {"mid": 1})

    def test_new_signal_only_needs_a_class(self):
        @register(SIGNALS, "cheapest")
        class Cheapest(Signal):
            def score(self, history):
                return -history.prices.iloc[-1]

        self.addCleanup(SIGNALS.pop, "cheapest")
        strategy = Strategy.from_dict({**self.config, "signal": {"name": "cheapest"}})
        self.assertEqual(strategy.target_weights(self.history).to_dict(), {"big": 1})

    def test_invalid_configurations(self):
        for change in [{"signal": {"name": "unknown"}}, {"top_n": 0}, {"top_n": 3, "pool": 2}]:
            with self.subTest(change=change), self.assertRaises(ConfigError):
                Strategy.from_dict({**self.config, **change})

    def test_negative_weights_are_refused(self):
        class Short(EqualWeight):
            def compute(self, history, coins):
                return pd.Series([1.5, -0.5], index=coins)

        strategy = Strategy(Momentum(days=1), top_n=2, weighting=Short())
        with self.assertRaises(ConfigError):
            strategy.target_weights(self.history)


if __name__ == "__main__":
    unittest.main()
