"""Check the parameter grid without fetching any market data."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from examples.quant import compare
from examples.sensitivity import analyze, plot_sensitivity
from src.exceptions import ConfigError


class TestSensitivity(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = {
            "directory": Path(__file__).resolve().parents[1] / "examples" / "data",
            "source": "csv", "start": "2026-02-28", "end": "2026-03-15",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        }
        cls.windows = (2, 3, 7)
        cls.summary, cls.curves = analyze(cls.config, cls.windows, top_n=2)

    def test_all_parameter_combinations_and_common_calendar(self):
        self.assertEqual(len(self.summary), 26)
        self.assertEqual(self.curves.shape, (16, 26))
        self.assertFalse(self.summary.duplicated(["frequency", "window_days", "strategy"]).any())
        self.assertTrue((self.curves.iloc[0] == 100).all())
        self.assertTrue((self.summary["min_history"] == 8).all())
        self.assertListEqual(list(self.curves.index), list(pd.date_range("2026-02-28", "2026-03-15")))
        for frequency, count in (("weekly", 2), ("monthly", 1)):
            subset = self.summary[self.summary["frequency"] == frequency]
            self.assertListEqual(sorted(subset["window_days"].unique()), [0, 2, 3, 7])
            self.assertEqual(len(subset[subset["strategy"] == "market"]), 1)
            self.assertTrue((subset["rebalances"] == count).all())
            self.assertTrue((subset.groupby("window_days").size().loc[[2, 3, 7]] == 4).all())

    def test_benchmark_and_metrics_match_a_direct_backtest(self):
        for frequency in ("weekly", "monthly"):
            expected = compare({**self.config, "frequency": frequency, "min_history": 8}, 3, 2)
            subset = self.summary[self.summary["frequency"] == frequency]
            for name, result in expected.items():
                with self.subTest(frequency=frequency, strategy=name):
                    window = 0 if name == "market" else 3
                    row = subset[(subset["strategy"] == name) & (subset["window_days"] == window)].iloc[0]
                    self.assertAlmostEqual(row["total_return"], result.metrics["total_return"])
                    self.assertAlmostEqual(row["sharpe"], result.metrics["sharpe"])
                    self.assertAlmostEqual(row["annualized_turnover"], result.annualized_turnover)
                    self.assertAlmostEqual(row["excess_return"],
                                           result.metrics["total_return"] - expected["market"].metrics["total_return"])

    def test_same_csv_source_and_common_history_for_all_windows(self):
        config = {**self.config, "min_history": 8}
        original = deepcopy(config)
        with patch("examples.sensitivity.compare", wraps=compare) as mocked:
            analyze(config, (2, 3), 2)
        self.assertEqual(config, original)
        self.assertEqual(mocked.call_count, 4)
        for call in mocked.call_args_list:
            self.assertEqual(call.args[0]["min_history"], 8)
            self.assertEqual(call.args[0]["source"], "csv")

    def test_fee_is_applied_to_every_scenario(self):
        net, _ = analyze({**self.config, "transaction_cost_bps": 10}, self.windows, 2)
        self.assertTrue((net["transaction_cost_bps"] == 10).all())
        self.assertTrue((net["total_cost"] >= 0).all())
        self.assertTrue((net["total_cost"] > 0).any())
        self.assertTrue((net["total_return"] <= self.summary["total_return"] + 1e-12).all())
        pd.testing.assert_series_equal(net["annualized_turnover"], self.summary["annualized_turnover"])

    def test_invalid_grid_and_network_source_are_refused(self):
        for windows in ((), (1,), (2, 2), (2.5,)):
            with self.subTest(windows=windows), self.assertRaises(ConfigError):
                analyze(self.config, windows, 2)
        with self.assertRaisesRegex(ConfigError, "CSV"):
            analyze({**self.config, "source": "api"}, (2, 3), 2)

    def test_plot_is_exported(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sensitivity.png"
            plot_sensitivity(self.summary, path)
            self.assertGreater(path.stat().st_size, 1000)
