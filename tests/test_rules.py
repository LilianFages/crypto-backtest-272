from unittest import TestCase

import pandas as pd

from crypto_backtest.data.market import History
from crypto_backtest.exceptions import ConfigError, DataError
from crypto_backtest.strategies.constraints import MaxWeight
from crypto_backtest.strategies.signals import LowVolatility, Momentum
from crypto_backtest.strategies.weighting import InverseVolatility


class TestRules(TestCase):
    def setUp(self):
        prices = pd.DataFrame({"a": [100, 110, 99], "b": [100, 105, 105]})
        self.history = History(prices, pd.Series(dtype=float))

    def test_momentum_uses_days_plus_one_closes(self):
        scores = Momentum(2).score(self.history)
        self.assertAlmostEqual(scores["a"], -0.01)
        self.assertAlmostEqual(scores["b"], 0.05)

    def test_low_vol_and_inverse_vol_use_the_same_returns(self):
        # A returns +10%, -10%. B returns +5%, 0%. Sigma(A) = 4 x sigma(B).
        self.assertEqual(LowVolatility(2).score(self.history).idxmax(), "b")
        weights = InverseVolatility(2).compute(self.history, self.history.prices.columns)
        self.assertAlmostEqual(weights["a"], 0.2)
        self.assertAlmostEqual(weights["b"], 0.8)

    def test_zero_volatility_is_explicit(self):
        prices = pd.DataFrame({"a": [100, 100, 100]})
        with self.assertRaises(DataError):
            InverseVolatility(2).compute(History(prices, pd.Series(dtype=float)), prices.columns)

    def test_cap_redistributes_excess_proportionally(self):
        raw = pd.Series([0.80, 0.15, 0.05])
        result = MaxWeight(0.50).apply(raw)
        pd.testing.assert_series_equal(result, pd.Series([0.50, 0.375, 0.125]))
        self.assertEqual(raw[0], 0.8)

    def test_redistribution_can_trigger_a_second_cap(self):
        weights = MaxWeight(0.4).apply(pd.Series([0.8, 0.18, 0.02]))
        pd.testing.assert_series_equal(weights, pd.Series([0.4, 0.4, 0.2]))

    def test_impossible_cap(self):
        with self.assertRaises(ConfigError):
            MaxWeight(0.30).apply(pd.Series([0.5, 0.3, 0.2]))
