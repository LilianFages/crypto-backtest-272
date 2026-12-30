"""Command line, configuration files and studies."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from crypto_backtest.cli import load_config, main
from crypto_backtest.config import Scenario
from examples.plots import make_plots
from examples.quant import build_strategies, compare
from examples.sensitivity import run_grid

CONFIGS = Path(__file__).parents[1] / "configs"
SETTINGS = {"top_n": 2, "pool": 3, "max_weight": 0.5}


class TestUsage(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.config = load_config(None)
        del self.config["strategy"]

    def run_command(self, *arguments):
        output = io.StringIO()
        with patch("sys.argv", ["crypto-backtest", *map(str, arguments)]), redirect_stdout(output):
            main()
        return output.getvalue()

    def test_demonstration(self):
        self.assertIn("Sharpe ratio", self.run_command())

    def test_configuration_file_and_output(self):
        path = self.directory / "config.json"
        config = load_config(None)
        path.write_text(json.dumps({**config, "directory": str(config["directory"])}), encoding="utf-8")
        self.run_command(path, "--output", self.directory / "results")
        self.assertTrue((self.directory / "results" / "metrics.csv").exists())

    def test_error_is_a_short_message(self):
        with self.assertRaisesRegex(SystemExit, "FileNotFoundError"):
            self.run_command("missing.json")

    def test_provided_configurations_are_valid(self):
        for path in CONFIGS.glob("*.json"):
            with self.subTest(path=path.name):
                Scenario.from_dict(load_config(path))

    def test_study_and_plots(self):
        results = compare(self.config, build_strategies(days=2, **SETTINGS))
        for name, result in results.items():
            result.to_csv(self.directory / name)
        figures = make_plots(self.directory)
        self.assertEqual(len(results), 5)
        self.assertEqual(len(list(figures.glob("*.png"))), 4)

    def test_sensitivity(self):
        table = run_grid(self.config, windows=[2, 3], frequencies=["weekly", "monthly"], **SETTINGS)
        self.assertEqual(len(table), 20)
        self.assertTrue((table.loc[table["strategy"] == "market", "excess_return"] == 0).all())


if __name__ == "__main__":
    unittest.main()
