"""Plot generation and date alignment using the offline demo exports."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd
from PIL import Image

from examples.plots import drawdowns, load_results, make_plots
from examples.quant import compare, export
from src.exceptions import DataError


class TestPlots(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        config = {
            "directory": Path(__file__).resolve().parents[1] / "examples" / "data",
            "source": "csv", "frequency": "weekly",
            "start": "2026-03-01", "end": "2026-03-15",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        }
        cls.results = compare(config, days=3, top_n=2)
        export(cls.results, cls.folder)

    def test_drawdown_from_running_peak(self):
        curves = pd.DataFrame({"first": [100, 110, 99, 120], "second": [100, 90, 100, 90]})
        expected = pd.DataFrame({"first": [0., 0., -0.1, 0.], "second": [0., -0.1, 0., -0.1]})
        pd.testing.assert_frame_equal(drawdowns(curves), expected)

    def test_loaded_curves_and_weights_match_backtest_results(self):
        curves, metrics, weights = load_results(self.folder)
        for name, result in self.results.items():
            pd.testing.assert_series_equal(curves[name], result.track_record.rename(name).rename_axis("date"),
                                           check_names=True, check_freq=False)
            pd.testing.assert_frame_equal(weights[name], result.effective_weights,
                                          check_names=False, check_freq=False)
            self.assertAlmostEqual(metrics.loc[name, "annualized_return"],
                                   result.metrics["annualized_return"])
            self.assertAlmostEqual(drawdowns(curves)[name].min(), result.metrics["max_drawdown"])

    def test_generates_four_pngs_without_network_or_mutating_csvs(self):
        path = self.folder / "market" / "track_record.csv"
        before = path.read_bytes()
        with patch("src.data.api_source.ApiSource.load", side_effect=AssertionError("Unexpected API call")):
            folder = make_plots(self.folder)
        self.assertEqual({p.name for p in folder.iterdir()},
                         {"performance.png", "drawdowns.png", "risk_return.png", "weights.png"})
        for path in folder.glob("*.png"):
            with Image.open(path) as figure:
                self.assertEqual(figure.format, "PNG")
                self.assertGreater(figure.width, 1000)
                self.assertGreater(figure.height, 500)
                figure.verify()
        self.assertEqual((self.folder / "market" / "track_record.csv").read_bytes(), before)

    def test_single_result_directory(self):
        curves, metrics, weights = load_results(self.folder / "market")
        self.assertEqual(list(curves), ["market"])
        self.assertEqual(list(metrics.index), ["market"])
        self.assertEqual(list(weights), ["market"])

    def test_missing_results_raise_package_error(self):
        with self.assertRaisesRegex(DataError, "No backtest results"):
            load_results(self.folder / "missing")

    def test_comparison_rejects_mismatched_calendars(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            self.results["market"].to_csv(out / "a")
            self.results["momentum_equal"].to_csv(out / "b")
            for filename in ("track_record.csv", "effective_weights.csv"):
                path = out / "b" / filename
                frame = pd.read_csv(path)
                frame.iloc[:-1].to_csv(path, index=False)
            with self.assertRaisesRegex(DataError, "same dates"):
                load_results(out)
