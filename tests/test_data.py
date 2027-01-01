"""Data sources and universes. The APIs are replaced by mocks: no network is needed."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from requests.exceptions import HTTPError, Timeout

from crypto_backtest import run_backtest
from crypto_backtest.data import DataLibrary
from crypto_backtest.data.coingecko import DELAY_WITH_KEY, DELAY_WITHOUT_KEY, CoinGecko
from crypto_backtest.exceptions import ApiError, BiasWarning, DataError, RateLimitError
from tests import DATA, make_config

MARKET_CAPS = {"bitcoin": 300, "ethereum": 100, "no-cap": 0, "tether": 200}


def milliseconds(day):
    return int(pd.Timestamp(day).timestamp() * 1000)


def candle(day, price):
    """Same format as Binance: the close price is in position 4 and the close time in position 6."""
    return [milliseconds(day), "0", "0", "0", str(price), "0", milliseconds(day) + 86_399_999]


class ApiTestCase(unittest.TestCase):
    """Replace both API clients and the pauses."""

    def setUp(self):
        self.gecko = self.replace("crypto_backtest.data.coingecko.CoinGeckoAPI").return_value
        self.gecko.session.headers = {}
        self.binance = self.replace("crypto_backtest.data.api_source.Client").return_value
        self.sleep = self.replace("time.sleep")
        for module in ["api_source", "library"]:
            today = self.replace(f"crypto_backtest.data.{module}.utc_today")
            today.return_value = pd.Timestamp("2026-03-10")

        self.gecko.get_coins_categories_list.return_value = [{"category_id": "layer-1"}]
        self.gecko.get_coins_markets.return_value = [{"id": "ethereum"}, {"id": "not-on-binance"}]
        self.gecko.get_exchanges_tickers_by_id.return_value = {"tickers": [
            {"coin_id": coin, "base": coin.upper(), "target": "USDT"} for coin in MARKET_CAPS
        ]}
        self.gecko.get_coin_market_chart_by_id.side_effect = lambda coin, currency, days: {
            "market_caps": [[milliseconds(day), MARKET_CAPS[coin]]
                            for day in pd.date_range("2025-03-11", "2026-03-09")]
        }
        self.binance.get_klines.return_value = [candle("2025-01-01", 100)]
        self.binance.get_historical_klines.side_effect = self.candles

    @staticmethod
    def candles(pair, interval, first, last):
        days = pd.date_range(pd.Timestamp(first, unit="ms"), pd.Timestamp(last, unit="ms"))
        return [candle(day, 100) for day in days]

    def replace(self, target, *value):
        patcher = patch(target, *value)
        self.addCleanup(patcher.stop)
        return patcher.start()


class TestApiSource(ApiTestCase):
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "download"
        self.config = {
            "source": "api", "directory": self.directory, "start": "2026-03-01", "end": "2026-03-05",
            "frequency": "weekly", "min_history": 2, "universe": {"coins": ["bitcoin", "ethereum"]},
            "strategy": {"signal": {"name": "market_cap"}, "top_n": 5, "weighting": {"name": "market_cap"}},
        }

    def test_same_result_with_api_and_csv(self):
        from_api = run_backtest(self.config)
        self.assertEqual(from_api.target_weights.iloc[0].to_dict(), {"bitcoin": 0.75, "ethereum": 0.25})
        from_csv = run_backtest({**self.config, "source": "csv"})
        pd.testing.assert_series_equal(from_api.value, from_csv.value)

    def test_existing_data_are_not_overwritten(self):
        run_backtest(self.config)
        with self.assertRaisesRegex(DataError, "already contains data"):
            run_backtest(self.config)

    def test_exchange_leaves_out_unusable_and_excluded_coins(self):
        self.config["universe"] = {"exchange": "binance", "exclude": ["teth*"]}
        result = run_backtest(self.config)
        self.assertEqual(list(result.target_weights.columns), ["bitcoin", "ethereum"])
        excluded = pd.read_csv(self.directory / "excluded.csv")
        self.assertEqual(list(excluded["coin_id"]), ["no-cap"])

    def test_theme_only_contains_its_members(self):
        self.config["universe"] = {"theme": "layer-1"}
        self.assertEqual(list(run_backtest(self.config).target_weights.columns), ["ethereum"])
        self.config["universe"] = {"theme": "unknown"}
        self.config["directory"] = self.directory / "other"
        with self.assertRaisesRegex(DataError, "Unknown CoinGecko theme"):
            run_backtest(self.config)

    def test_coin_chosen_by_the_user_is_never_left_out(self):
        for coin in ["no-cap", "not-on-binance"]:
            self.config["universe"] = {"coins": ["bitcoin", coin]}
            with self.subTest(coin=coin), self.assertRaisesRegex(DataError, coin):
                run_backtest(self.config)

    def test_missing_candle_is_an_error(self):
        self.binance.get_historical_klines.side_effect = None
        self.binance.get_historical_klines.return_value = [
            candle("2026-02-27", 100), candle("2026-03-01", 100)]
        with self.assertRaisesRegex(DataError, "Missing daily price"):
            run_backtest(self.config)

    def test_failed_request_stops_the_download(self):
        self.config["universe"] = {"exchange": "binance"}
        self.binance.get_klines.side_effect = Timeout("no answer")
        with self.assertRaises(ApiError):
            run_backtest(self.config)
        self.assertFalse(self.directory.exists())

    def test_market_caps_older_than_365_days_are_refused(self):
        self.config.update(start="2025-03-01", end="2025-03-05")
        with self.assertRaisesRegex(DataError, "365 days"):
            run_backtest(self.config)

    def test_end_date_must_be_in_the_past(self):
        with self.assertRaisesRegex(DataError, "before today"):
            run_backtest({**self.config, "end": "2026-03-10"})


class TestDataLibrary(ApiTestCase):
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = DataLibrary(Path(temporary.name) / "library")

    def test_download_then_backtest_then_delete(self):
        self.assertEqual(self.library.datasets(), [])
        progress = []
        dataset = self.library.download("Mine", {"coins": ["bitcoin", "ethereum"]},
                                        lambda done, total: progress.append((done, total)))
        self.assertEqual(progress, [(0, 2), (1, 2)])
        self.assertEqual(self.library.datasets(), [dataset])
        self.assertEqual(self.library.coins(dataset), ["bitcoin", "ethereum"])

        # The whole period can be used, even with a signal on 30 days.
        config = make_config(directory=self.library.path(dataset), universe=dataset.universe,
                             start=dataset.start, end=dataset.end, min_history=31)
        self.assertEqual(len(run_backtest(config).value), 361)

        self.library.delete(dataset)
        self.assertEqual(self.library.datasets(), [])

    def test_failed_download_leaves_nothing(self):
        self.binance.get_klines.side_effect = Timeout("no answer")
        with self.assertRaises(ApiError):
            self.library.download("Mine", {"coins": ["bitcoin"]})
        self.assertEqual(self.library.datasets(), [])

    def test_folder_is_in_the_home_folder_by_default(self):
        self.assertEqual(DataLibrary().directory, Path.home() / "crypto-backtest")


class TestCoinGecko(ApiTestCase):
    def test_all_the_pages_are_read(self):
        page = [{"coin_id": "bitcoin", "base": "BTC", "target": "EUR"}] * 100
        last_page = [{"coin_id": "bitcoin", "base": "BTC", "target": "USDT"}]
        self.gecko.get_exchanges_tickers_by_id.side_effect = [{"tickers": page}, {"tickers": last_page}]
        self.assertEqual(CoinGecko().usdt_pairs(["bitcoin"]), {"bitcoin": "BTCUSDT"})

    def test_call_is_repeated_when_the_limit_is_reached(self):
        self.gecko.get_coins_categories_list.side_effect = [
            HTTPError("429 Too Many Requests"), [{"category_id": "layer-1"}]]
        self.assertEqual(CoinGecko().themes(), ["layer-1"])
        self.sleep.assert_any_call(60)

    def test_error_after_the_last_attempt(self):
        self.gecko.get_coins_categories_list.side_effect = HTTPError("429 Too Many Requests")
        with self.assertRaises(RateLimitError):
            CoinGecko().themes()
        self.assertEqual(self.gecko.get_coins_categories_list.call_count, 4)

    def test_key_is_optional(self):
        for key, delay in [("", DELAY_WITHOUT_KEY), ("my-key", DELAY_WITH_KEY)]:
            with self.subTest(key=key), patch.dict(os.environ, {"COINGECKO_API_KEY": key}):
                self.assertEqual(CoinGecko().delay, delay)


class TestCsvSource(unittest.TestCase):
    def setUp(self):
        self.config = make_config()

    def test_theme_warns_about_the_bias(self):
        self.config.update(universe={"theme": "demo_theme"}, start="2026-03-08")
        with self.assertWarnsRegex(BiasWarning, "2026-03-16"):
            result = run_backtest(self.config)
        self.assertNotIn("coin_a", result.target_weights)

    def test_unknown_data_are_errors(self):
        for change in [{"directory": DATA / "missing"}, {"universe": {"theme": "unknown"}},
                       {"universe": {"coins": ["coin_a", "unknown"]}}]:
            with self.subTest(change=change), self.assertRaises(DataError):
                run_backtest({**self.config, **change})


if __name__ == "__main__":
    unittest.main()
