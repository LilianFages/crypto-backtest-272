from unittest import TestCase
from unittest.mock import Mock

import pandas as pd

from src.data.market import History
from src.exceptions import ConfigError, DataError
from src.strategies.constraints import MaxWeight
from src.strategies.signals import LowVolatility, Momentum
from src.strategies.strategy import Strategy
from src.strategies.weighting import EqualWeight, InverseVolatility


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

    def test_cap_redistributes_only_to_positive_weights(self):
        raw = pd.Series([0.8, 0.2, 0.0])
        pd.testing.assert_series_equal(MaxWeight(0.5).apply(raw), pd.Series([0.5, 0.5, 0.0]))
        with self.assertRaises(ConfigError):
            MaxWeight(0.5).apply(pd.Series([1.0, 0.0]))

    def test_invalid_signal_fails_with_data_error(self):
        signal = Mock()
        strategy = Strategy(2, signal, EqualWeight(), [])
        for scores in ([1, 2], pd.Series([1.0, float("nan")], index=["a", "b"]),
                       pd.Series(["x", "y"], index=["a", "b"]),
                       pd.Series([1j, 2j], index=["a", "b"])):
            with self.subTest(scores=scores), self.assertRaises(DataError):
                signal.score.return_value = scores
                strategy.target_weights(self.history)

    def test_invalid_weighting_is_rejected_before_constraints(self):
        weighting, constraint = Mock(), Mock()
        strategy = Strategy(2, Momentum(2), weighting, [constraint])
        for weights in ([0.5, 0.5], pd.Series([0.8, 0.8], index=["a", "b"]),
                        pd.Series([-0.5, 1.5], index=["a", "b"]),
                        pd.Series([float("nan"), 1.0], index=["a", "b"]),
                        pd.Series(["0.5", "0.5"], index=["a", "b"])):
            with self.subTest(weights=weights), self.assertRaises(ConfigError):
                weighting.compute.return_value = weights
                strategy.target_weights(self.history)
        constraint.apply.assert_not_called()

    def test_invalid_constraint_is_rejected_before_the_next_constraint(self):
        bad, later = Mock(), Mock()
        bad.apply.return_value = pd.Series([2.0, -1.0], index=["a", "b"])
        strategy = Strategy(2, Momentum(2), EqualWeight(), [bad, later])
        with self.assertRaises(ConfigError):
            strategy.target_weights(self.history)
        later.apply.assert_not_called()
