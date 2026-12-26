"""End-to-end checks for the five scenarios on the offline example."""

from copy import deepcopy
from pathlib import Path
from statistics import stdev
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from examples.quant import compare, export
from src.exceptions import DataError


class TestQuantComparison(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = {
            "directory": Path(__file__).resolve().parents[1] / "examples" / "data",
            "source": "csv", "frequency": "weekly",
            "start": "2026-03-01", "end": "2026-03-15",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        }
        cls.results = compare(cls.config, days=3, top_n=2)

    def test_calendar_and_base_are_identical(self):
        dates = pd.date_range("2026-03-01", "2026-03-15")
        self.assertEqual(len(self.results), 5)
        for result in self.results.values():
            self.assertListEqual(list(result.track_record.index), list(dates))
            self.assertListEqual(list(result.target_weights.index), list(dates[::7]))
            self.assertEqual(result.track_record.iloc[0], 100)
            self.assertTrue(((result.target_weights > 0).sum(axis=1) == 2).all())

    def test_signal_selects_and_weighting_only_allocates(self):
        # The March 8 decision uses closes from March 4 through March 7.
        for signal, expected in [("momentum", {"coin_b", "coin_c"}), ("low_vol", {"coin_a", "coin_b"})]:
            for weighting in ("equal", "inverse_vol"):
                result = self.results[f"{signal}_{weighting}"]
                weights = result.target_weights.loc["2026-03-08"]
                self.assertEqual(set(weights[weights > 0].index), expected)
                if weighting == "equal":
                    self.assertEqual(weights.max(), 0.5)

    def test_inverse_vol_uses_the_selected_assets_and_the_configured_window(self):
        sigma_b = stdev([98 / 99 - 1, 102 / 98 - 1, 101 / 102 - 1])
        sigma_c = stdev([104 / 102 - 1, 99 / 104 - 1, 105 / 99 - 1])
        weights = self.results["momentum_inverse_vol"].target_weights.loc["2026-03-08"]
        self.assertAlmostEqual(weights["coin_b"], sigma_c / (sigma_b + sigma_c))
        self.assertAlmostEqual(weights["coin_c"], sigma_b / (sigma_b + sigma_c))

    def test_api_download_is_shared_and_input_is_unchanged(self):
        config = {**self.config, "source": "api"}
        original = deepcopy(config)
        with patch("examples.quant.run_backtest") as run:
            compare(config, days=30, top_n=3)
        requests = [call.args[0] for call in run.call_args_list]
        self.assertEqual([r["source"] for r in requests], ["api"] + ["csv"] * 4)
        self.assertTrue(all(r["min_history"] == 31 for r in requests))
        self.assertEqual(requests[0]["strategy"]["signal"]["name"], "market_cap")
        self.assertEqual(config, original)

    def test_longer_history_requirement_is_preserved(self):
        with self.assertRaisesRegex(DataError, "eligible"):
            compare({**self.config, "min_history": 100}, days=3, top_n=2)

    def test_aggregate_exports_match_the_individual_results(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            export(self.results, out)
            curves = pd.read_csv(out / "track_records.csv", index_col="date")
            summary = pd.read_csv(out / "summary.csv", index_col="strategy")
            self.assertEqual(curves.shape, (15, 5))
            self.assertEqual(summary.shape, (5, 5))
            for name, result in self.results.items():
                self.assertAlmostEqual(curves[name].iloc[-1], result.track_record.iloc[-1])
                self.assertAlmostEqual(summary.loc[name, "sharpe"], result.metrics["sharpe"])
                self.assertTrue((out / name / "effective_weights.csv").is_file())
