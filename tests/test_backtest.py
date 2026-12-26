from copy import deepcopy
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from src import run_backtest
from src.config import SOURCES
from src.data.csv_source import CsvSource
from src.exceptions import ConfigError, DataError
from src.strategies.registry import CONSTRAINTS, SIGNALS, WEIGHTINGS, register
from src.strategies.constraints import Constraint
from src.strategies.signals import Signal
from src.strategies.weighting import Weighting

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


class TestBacktest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = copytree(DATA, Path(temp.name) / "data")
        self.config = {
            "source": "csv", "directory": self.path,
            "start": "2026-03-01", "end": "2026-03-15",
            "frequency": "weekly", "min_history": 3,
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
            "strategy": {
                "signal": {"name": "market_cap"},
                "top_n": 3,
                "weighting": {"name": "market_cap"},
                "constraints": [{"name": "max_weight", "limit": 0.5}],
            },
        }

    def test_drift_between_trades(self):
        result = run_backtest(self.config)
        self.assertEqual(len(result.target_weights), 3)
        self.assertEqual(len(result.effective_weights), 15)
        self.assertAlmostEqual(result.effective_weights.iloc[1]["coin_a"], 55 / 105)
        self.assertAlmostEqual(result.value.iloc[1], 105)
        self.assertAlmostEqual(result.value.iloc[2], 99.5)
        self.assertAlmostEqual(result.metrics["total_return"], 0.0207142857142857)
        self.assertAlmostEqual(result.metrics["max_drawdown"], 0.9942857142857143 / 1.05 - 1)

    def test_rebalance_day_uses_previous_holdings_for_pnl(self):
        result = run_backtest(self.config)
        # A, B and C all return to their starting price on March 8.
        self.assertAlmostEqual(result.value.loc["2026-03-08"], 100)
        self.assertEqual(result.target_weights.iloc[0]["coin_d"], 0)
        self.assertEqual(result.target_weights.iloc[1]["coin_d"], 0.5)

    def test_new_listing_needs_three_completed_closes(self):
        self.config["frequency"] = "daily"
        weights = run_backtest(self.config).target_weights
        self.assertEqual(weights.loc["2026-03-06", "coin_d"], 0)
        self.assertEqual(weights.loc["2026-03-07", "coin_d"], 0.5)

    def test_future_cap_cannot_change_a_past_decision(self):
        before = run_backtest(self.config)
        path = self.path / "caps.csv"
        caps = pd.read_csv(path)
        # The trade on March 8 can use data available through March 7.
        mask = (caps.available_date >= "2026-03-08") & (caps.coin_id == "coin_a")
        caps.loc[mask, "cap_usd"] = 2_000_000_000
        caps.to_csv(path, index=False)
        after = run_backtest(self.config)
        pd.testing.assert_frame_equal(before.target_weights.iloc[:2], after.target_weights.iloc[:2])
        self.assertNotEqual(before.target_weights.iloc[2]["coin_a"], after.target_weights.iloc[2]["coin_a"])

    def test_theme_uses_dated_membership(self):
        self.config["universe"] = {"theme": "demo_defi"}
        self.config["strategy"]["weighting"] = {"name": "equal"}
        result = run_backtest(self.config)
        self.assertAlmostEqual(result.target_weights.iloc[0]["coin_a"], 1 / 3)
        self.assertEqual(result.target_weights.iloc[1]["coin_a"], 0)

    def test_theme_pair_must_match_local_assets(self):
        self.config["universe"] = {"theme": "demo_defi"}
        (self.path / "themes.csv").write_text(
            "as_of,theme,coin_id,pair\n2026-02-28,demo_defi,coin_a,WRONGUSDT\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(DataError, "pair.*coin_a"):
            run_backtest(self.config)

    def test_future_theme_entrant_needs_metadata_only_when_used(self):
        self.config.update(universe={"theme": "demo_defi"}, end="2026-03-10")
        expected = run_backtest(self.config)
        path = self.path / "themes.csv"
        with path.open("a", encoding="utf-8") as file:
            file.write("\n2026-03-12,demo_defi,coin_e\n")
        observed = run_backtest(self.config)
        pd.testing.assert_frame_equal(observed.target_weights, expected.target_weights)
        self.config["end"] = "2026-03-15"
        with self.assertRaisesRegex(DataError, "coin_e"):
            run_backtest(self.config)

    def test_missing_trading_pair(self):
        path = self.path / "assets.csv"
        table = pd.read_csv(path)
        table.loc[0, "pair"] = ""
        table.to_csv(path, index=False)
        with self.assertRaisesRegex(DataError, "pair"):
            run_backtest(self.config)

    def test_quant_scenario_does_not_read_caps(self):
        (self.path / "caps.csv").unlink()
        self.config["strategy"] = {
            "signal": {"name": "momentum", "days": 3}, "top_n": 2,
            "weighting": {"name": "inverse_vol", "days": 3},
        }
        result = run_backtest(self.config)
        for frame in [result.target_weights, result.effective_weights]:
            self.assertTrue((frame >= 0).all().all())
            self.assertTrue((abs(frame.sum(axis=1) - 1) < 1e-10).all())

    def test_missing_cap_even_if_equal_weighted(self):
        self.config["strategy"]["weighting"] = {"name": "equal"}
        path = self.path / "caps.csv"
        rows = pd.read_csv(path)
        rows[rows.available_date != "2026-02-28"].to_csv(path, index=False)
        with self.assertRaisesRegex(DataError, "2026-02-28"):
            run_backtest(self.config)

    def test_missing_close_on_held_coin(self):
        path = self.path / "prices.csv"
        rows = pd.read_csv(path)
        rows[rows.date != "2026-03-02"].to_csv(path, index=False)
        with self.assertRaisesRegex(DataError, "2026-03-02"):
            run_backtest(self.config)

    def test_new_signal_requires_no_engine_change(self):
        with patch.dict(SIGNALS):
            @register(SIGNALS, "lowest_price")
            class LowestPrice(Signal):
                def score(self, history):
                    return -history.prices.iloc[-1]

            self.config["strategy"] = {
                "signal": {"name": "lowest_price"}, "top_n": 1,
                "weighting": {"name": "equal"},
            }
            result = run_backtest(self.config)
            self.assertEqual(result.target_weights.iloc[0]["coin_c"], 1)

    def test_new_weighting_and_constraint_require_no_engine_change(self):
        with patch.dict(WEIGHTINGS), patch.dict(CONSTRAINTS):
            @register(WEIGHTINGS, "rank_weight")
            class RankWeight(Weighting):
                def compute(self, history, selected):
                    ranks = pd.Series(range(len(selected), 0, -1), index=selected, dtype=float)
                    return ranks / ranks.sum()

            @register(CONSTRAINTS, "blend_equal")
            class BlendEqual(Constraint):
                def apply(self, weights):
                    return (weights + 1 / len(weights)) / 2

            self.config["strategy"] = {
                "signal": {"name": "market_cap"}, "top_n": 3,
                "weighting": {"name": "rank_weight"},
                "constraints": [{"name": "blend_equal"}],
            }
            weights = run_backtest(self.config).target_weights.iloc[0]
            self.assertAlmostEqual(weights["coin_a"], (0.5 + 1 / 3) / 2)
            self.assertAlmostEqual(weights["coin_b"], 1 / 3)
            self.assertAlmostEqual(weights["coin_c"], (1 / 6 + 1 / 3) / 2)

    def test_source_can_be_swapped_without_changing_results(self):
        original = run_backtest(self.config)
        data = CsvSource(self.path).load(self.config["universe"], pd.Timestamp("2026-02-26"),
                                          pd.Timestamp("2026-03-15"), True)

        class MemorySource:
            def __init__(self, directory):
                self.data = data

            def load(self, universe, first_day, end, need_caps, decision_dates=None):
                return self.data

        with patch.dict(SOURCES, {"memory": MemorySource}):
            self.config["source"] = "memory"
            replay = run_backtest(self.config)
            pd.testing.assert_series_equal(original.value, replay.value)

    def test_config_unchanged_and_result_exported(self):
        self.config["initial_value"] = 5000
        scenario = deepcopy(self.config)
        result = run_backtest(scenario)
        self.assertEqual(scenario, self.config)
        self.assertEqual(result.value.iloc[0], 5000)
        self.assertEqual(result.track_record.iloc[0], 100)
        output = self.path / "output"
        result.to_csv(output)
        self.assertEqual({p.name for p in output.iterdir()}, {
            "track_record.csv", "target_weights.csv", "effective_weights.csv", "metrics.csv",
            "rebalancing.csv",
        })

    def test_invalid_scenario_does_not_fall_back_silently(self):
        for change in [{"frequency": "other"}, {"initial_value": -100}, {"source": "unknown"}]:
            with self.subTest(change=change), self.assertRaises(ConfigError):
                run_backtest(self.config | change)

    def test_trade_close_cannot_change_its_own_momentum_signal(self):
        self.config["strategy"] = {
            "signal": {"name": "momentum", "days": 2}, "top_n": 1,
            "weighting": {"name": "equal"},
        }
        original = run_backtest(self.config)
        path = self.path / "prices.csv"
        prices = pd.read_csv(path)
        prices.loc[(prices.date == "2026-03-01") & (prices.coin_id == "coin_b"), "close"] = 500
        prices.to_csv(path, index=False)
        changed = run_backtest(self.config)
        pd.testing.assert_series_equal(original.target_weights.iloc[0], changed.target_weights.iloc[0])
        self.assertEqual(changed.target_weights.iloc[0]["coin_c"], 1.0)

    def test_future_theme_membership_cannot_be_used(self):
        self.config["universe"] = {"theme": "demo_defi"}
        path = self.path / "themes.csv"
        rows = pd.read_csv(path)
        rows[rows.as_of >= "2026-03-01"].to_csv(path, index=False)
        with self.assertRaisesRegex(DataError, "snapshot"):
            run_backtest(self.config)

    def test_missing_data_before_start_is_not_silently_ignored(self):
        self.config["min_history"] = 100
        with self.assertRaisesRegex(DataError, "eligible"):
            run_backtest(self.config)

    def test_low_vol_theme_is_also_a_configuration(self):
        self.config.update(universe={"theme": "demo_defi"}, frequency="monthly")
        self.config["strategy"] = {
            "signal": {"name": "low_vol", "days": 3}, "top_n": 2,
            "weighting": {"name": "equal"},
        }
        result = run_backtest(self.config)
        self.assertEqual(result.target_weights.shape, (1, 2))
        self.assertEqual(result.target_weights.iloc[0].tolist(), [0.5, 0.5])

    def test_universe_and_date_types_are_checked(self):
        for change in [
            {"start": ["2026-03-01"]},
            {"start": pd.Timestamp("2026-03-01 12:00")},
            {"end": pd.Timestamp("2026-03-15", tz="UTC")},
            {"universe": {"coins": ["coin_a", 2]}},
            {"universe": {"coins": ["coin_a", " "]}},
            {"universe": {"theme": 1}},
        ]:
            with self.subTest(change=change), self.assertRaises(ConfigError):
                run_backtest({**self.config, **change})

    def test_csv_cap_observation_date_cannot_be_in_the_future(self):
        path = self.path / "caps.csv"
        caps = pd.read_csv(path)
        dates = pd.to_datetime(caps["available_date"])
        caps["observed_date"] = (dates - pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
        caps.to_csv(path, index=False)
        run_backtest(self.config)
        caps.loc[caps["available_date"] == "2026-02-28", "observed_date"] = "2026-03-02"
        caps.to_csv(path, index=False)
        with self.assertRaisesRegex(DataError, "observed_date"):
            run_backtest(self.config)

    def test_duplicate_daily_close_is_rejected(self):
        path = self.path / "prices.csv"
        prices = pd.read_csv(path)
        pd.concat([prices, prices.iloc[[0]]]).to_csv(path, index=False)
        with self.assertRaises(DataError):
            run_backtest(self.config)

    def test_zero_weight_does_not_require_execution_or_valuation_prices(self):
        # The second asset is selected but has zero target weight; no trade or holding.
        with patch.dict(WEIGHTINGS):
            @register(WEIGHTINGS, "first_only")
            class FirstOnly(Weighting):
                def compute(self, history, selected):
                    return pd.Series([1.0, 0.0], index=selected)

            self.config["end"] = "2026-03-03"
            self.config["strategy"] = {
                "signal": {"name": "market_cap"}, "top_n": 2,
                "weighting": {"name": "first_only"},
            }
            path = self.path / "prices.csv"
            rows = pd.read_csv(path)
            missing = (rows.coin_id == "coin_b") & (rows.date >= "2026-03-01")
            rows[~missing].to_csv(path, index=False)
            result = run_backtest(self.config)
            self.assertEqual(result.target_weights["coin_b"].tolist(), [0])
            self.assertEqual(result.effective_weights["coin_b"].tolist(), [0, 0, 0])
            self.assertEqual(result.effective_weights["coin_a"].tolist(), [1, 1, 1])
            for actual, expected in zip(result.track_record, [100, 110, 99]):
                self.assertAlmostEqual(actual, expected)
