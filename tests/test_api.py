"""Exercise the data providers without a network connection or API credentials."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import pandas as pd
from requests.exceptions import Timeout

from src import run_backtest
from src.data.binance import daily_closes
from src.data.coingecko import CoinGecko
from src.exceptions import DataError


def milliseconds(date):
    return int(pd.Timestamp(date, tz="UTC").timestamp() * 1000)


def candle(day, close):
    start = milliseconds(day)
    return [start, "0", "0", "0", str(close), "0", start + 86_400_000 - 1]


class TestProviders(TestCase):
    def setUp(self):
        client = patch("src.data.coingecko.CoinGeckoAPI")
        self.cg = client.start().return_value
        self.addCleanup(client.stop)
        self.provider = CoinGecko()
        self.start = pd.Timestamp("2026-03-01")
        self.end = pd.Timestamp("2026-03-03")
        self.btc = {"coin_id": "bitcoin", "base": "BTC", "target": "USDT"}

    @patch("src.data.coingecko.sleep")
    def test_second_page_and_quote_currency(self, sleep):
        tickers = self.cg.get_exchanges_tickers_by_id
        tickers.side_effect = [
            {"tickers": [dict(self.btc, target="EUR")] * 100},
            {"tickers": [self.btc]},
        ]
        self.assertEqual(self.provider.pairs_for(["bitcoin"]), {"bitcoin": "BTCUSDT"})
        tickers.assert_called_with("binance", page=2)
        sleep.assert_called_once()

    def test_unknown_pair_is_an_error(self):
        self.cg.get_exchanges_tickers_by_id.return_value = {"tickers": [self.btc]}
        with self.assertRaisesRegex(DataError, "ethereum"):
            self.provider.pairs_for(["ethereum"])

    @patch("src.data.coingecko.sleep")
    def test_malformed_ticker_pages_raise_package_error(self, sleep):
        for response in ({}, {"tickers": None}, {"tickers": [{"coin_id": "bitcoin"}]},
                         {"tickers": [dict(self.btc, base=123)]}):
            self.cg.get_exchanges_tickers_by_id.return_value = response
            with self.subTest(response=response), self.assertRaisesRegex(DataError, "ticker"):
                self.provider.pairs_for(["bitcoin"])

    @patch("src.data.coingecko.sleep")
    def test_pagination_refuses_nonconsecutive_repeated_pages(self, sleep):
        first = [dict(self.btc, target="EUR")] * 100
        second = [dict(self.btc, target="GBP")] * 100
        self.cg.get_exchanges_tickers_by_id.side_effect = [
            {"tickers": first}, {"tickers": second}, {"tickers": first},
        ]
        with self.assertRaisesRegex(DataError, "Repeated"):
            self.provider.pairs_for(["bitcoin"])

    @patch("src.data.coingecko.sleep")
    def test_malformed_cap_payload_raises_package_error(self, sleep):
        for response in ({}, {"market_caps": [[None, 100]]},
                         {"market_caps": [[milliseconds("2026-03-01"), "invalid"]]}):
            self.cg.get_coin_market_chart_by_id.return_value = response
            with self.subTest(response=response), self.assertRaisesRegex(DataError, "bitcoin"):
                self.provider.market_caps("bitcoin", self.start, self.end)

    def test_malformed_binance_candle_raises_package_error(self):
        client = Mock()
        client.get_klines.return_value = [candle("2026-03-01", 100)]
        for response in (None, [[]], [candle("2026-03-01", "invalid")]):
            client.get_historical_klines.return_value = response
            with self.subTest(response=response), self.assertRaisesRegex(DataError, "BTCUSDT"):
                daily_closes(client, "BTCUSDT", self.start, self.end)

    def test_caps_use_only_midnight_observations_and_allow_for_publication(self):
        self.cg.get_coin_market_chart_by_id.return_value = {
            "market_caps": [
                [milliseconds("2026-02-28"), 700],
                [milliseconds("2026-03-01"), 800],
                [milliseconds("2026-03-01 10:00"), 999],
            ]
        }
        caps = self.provider.market_caps("bitcoin", self.start, self.end)
        self.assertEqual(caps["cap_usd"].tolist(), [700, 800])
        self.assertEqual(caps["available_date"].tolist(), [self.start, pd.Timestamp("2026-03-02")])

    def test_historical_caps_outside_coverage(self):
        self.cg.get_coin_market_chart_by_id.return_value = {
            "market_caps": [[milliseconds("2026-03-10"), 700]]
        }
        with self.assertRaisesRegex(DataError, "365"):
            self.provider.market_caps("bitcoin", self.start, self.end)

    def test_binance_gap_is_not_a_late_listing(self):
        client = Mock()
        client.get_klines.return_value = [candle("2026-03-01", 100)]
        client.get_historical_klines.return_value = [candle("2026-03-02", 101), candle("2026-03-03", 102)]
        with self.assertRaisesRegex(DataError, "BTCUSDT"):
            daily_closes(client, "BTCUSDT", self.start, self.end)

    def test_binance_accepts_late_listing(self):
        client = Mock()
        client.get_klines.return_value = [candle("2026-03-02", 101)]
        client.get_historical_klines.return_value = [candle("2026-03-02", 101), candle("2026-03-03", 102)]
        first, closes = daily_closes(client, "BTCUSDT", self.start, self.end)
        self.assertEqual(first, pd.Timestamp("2026-03-02"))
        self.assertEqual(closes.tolist(), [101, 102])


class TestApiSource(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "download"
        # Keep the mock historical-data window independent of the test execution date.
        clock = patch("src.data.api_source.utc_today", return_value=pd.Timestamp("2026-03-10"))
        clock.start()
        self.addCleanup(clock.stop)
        self.config = {
            "source": "api", "directory": self.folder,
            "start": "2026-03-01", "end": "2026-03-03",
            "frequency": "weekly", "min_history": 1,
            "universe": {"coins": ["bitcoin", "ethereum"]},
            "strategy": {
                "signal": {"name": "market_cap"}, "top_n": 2,
                "weighting": {"name": "market_cap"},
            },
        }
        for name, location in [
            ("cg", "src.data.coingecko.CoinGeckoAPI"),
            ("binance", "src.data.api_source.Client"),
        ]:
            client = patch(location)
            setattr(self, name, client.start().return_value)
            self.addCleanup(client.stop)
        self.cg.get_exchanges_tickers_by_id.return_value = {"tickers": [
            {"coin_id": "bitcoin", "base": "BTC", "target": "USDT"},
            {"coin_id": "ethereum", "base": "ETH", "target": "USDT"},
        ]}
        self.binance.get_klines.return_value = [candle("2026-01-01", 90)]
        self.binance.get_historical_klines.side_effect = [
            [candle("2026-02-28", 100), candle("2026-03-01", 100),
             candle("2026-03-02", 110), candle("2026-03-03", 99)],
            [candle("2026-02-28", 100), candle("2026-03-01", 100),
             candle("2026-03-02", 100), candle("2026-03-03", 100)],
        ]

    @patch("src.data.coingecko.sleep")
    def test_real_format_to_csv_to_backtest(self, sleep):
        self.cg.get_coin_market_chart_by_id.side_effect = [
            {"market_caps": [[milliseconds("2026-02-27"), 300]]},
            {"market_caps": [[milliseconds("2026-02-27"), 100]]},
        ]
        direct = run_backtest(self.config)
        self.assertAlmostEqual(direct.target_weights.iloc[0]["bitcoin"], 0.75)
        self.assertAlmostEqual(direct.value.iloc[1], 107.5)
        self.assertAlmostEqual(direct.value.iloc[2], 99.25)
        replay = run_backtest({**self.config, "source": "csv"})
        pd.testing.assert_series_equal(direct.value, replay.value, check_exact=True)
        pd.testing.assert_frame_equal(direct.target_weights, replay.target_weights)
        pd.testing.assert_frame_equal(direct.effective_weights, replay.effective_weights)
        self.assertEqual(direct.metrics, replay.metrics)
        self.assertEqual(self.binance.get_historical_klines.call_count, 2)

    def test_momentum_skips_capitalisations(self):
        self.config["strategy"] = {
            "signal": {"name": "momentum", "days": 1},
            "top_n": 2, "weighting": {"name": "equal"},
        }
        self.binance.get_historical_klines.side_effect = None
        self.binance.get_historical_klines.return_value = [
            candle("2026-02-27", 98), candle("2026-02-28", 100), candle("2026-03-01", 100),
            candle("2026-03-02", 110), candle("2026-03-03", 99),
        ]
        run_backtest(self.config)
        self.cg.get_coin_market_chart_by_id.assert_not_called()
        self.assertFalse((self.folder / "caps.csv").exists())

    def test_timeout_preserves_cause_and_leaves_no_partial_download(self):
        self.cg.get_exchanges_tickers_by_id.side_effect = Timeout("provider unavailable")
        with self.assertRaises(DataError) as error:
            run_backtest(self.config)
        self.assertIsInstance(error.exception.__cause__, Timeout)
        self.assertFalse(self.folder.exists())

    def test_current_membership_cannot_be_applied_to_the_past(self):
        self.config["universe"] = {"theme": "decentralized-finance-defi"}
        with self.assertRaisesRegex(DataError, "dated membership"):
            run_backtest(self.config)
        self.cg.get_exchanges_tickers_by_id.assert_not_called()

    def _set_theme(self, text):
        self.config["universe"] = {"theme": "demo"}
        self.folder.mkdir(exist_ok=True)
        path = self.folder / "themes.csv"
        path.write_text(text, encoding="utf-8")
        return path

    @patch("src.data.coingecko.sleep")
    def test_theme_change_takes_effect_on_the_next_day_and_replays(self, sleep):
        self.config["frequency"] = "daily"
        history = self._set_theme(
            "as_of,theme,coin_id,pair\n"
            "2026-02-28,demo,bitcoin,BTCUSDT\n"
            "2026-03-01,demo,ethereum,ETHUSDT\n"
            "2026-03-03,demo,unused,UNUSEDUSDT\n"
        )
        original = history.read_bytes()
        self.cg.get_coin_market_chart_by_id.side_effect = [
            {"market_caps": [[milliseconds("2026-02-27"), 300]]},
            {"market_caps": [[milliseconds("2026-02-28"), 100], [milliseconds("2026-03-01"), 101]]},
        ]
        live = run_backtest(self.config)
        self.assertEqual(live.target_weights["bitcoin"].tolist(), [1, 0, 0])
        self.assertEqual(live.target_weights["ethereum"].tolist(), [0, 1, 1])
        self.assertAlmostEqual(live.value.iloc[-1], 110)
        self.assertEqual(history.read_bytes(), original)
        self.cg.get_coins_markets.assert_not_called()
        self.cg.get_exchanges_tickers_by_id.assert_not_called()
        replay = run_backtest({**self.config, "source": "csv"})
        pd.testing.assert_series_equal(live.track_record, replay.track_record, check_exact=True)
        pd.testing.assert_frame_equal(live.target_weights, replay.target_weights, check_exact=True)
        pd.testing.assert_frame_equal(live.effective_weights, replay.effective_weights, check_exact=True)
        self.assertEqual(live.metrics, replay.metrics)
        self.assertEqual(self.binance.get_historical_klines.call_count, 2)

    @patch("src.data.coingecko.sleep")
    def test_only_assets_needed_by_weekly_rebalances_are_downloaded(self, sleep):
        self._set_theme(
            "as_of,theme,coin_id\n"
            "2026-02-01,demo,old\n"
            "2026-02-28,demo,bitcoin\n"
            "2026-02-28,other,unrelated\n"
            "2026-03-01,demo,later\n"
        )
        self.cg.get_coin_market_chart_by_id.return_value = {
            "market_caps": [[milliseconds("2026-02-27"), 300]]
        }
        live = run_backtest(self.config)
        self.assertEqual(live.target_weights.columns.tolist(), ["bitcoin"])
        self.cg.get_exchanges_tickers_by_id.assert_called_once_with("binance", page=1)
        self.binance.get_historical_klines.assert_called_once()

    def test_missing_first_snapshot_fails_before_download(self):
        self._set_theme("as_of,theme,coin_id\n2026-03-01,demo,bitcoin\n")
        with self.assertRaisesRegex(DataError, "2026-02-28"):
            run_backtest(self.config)
        self.cg.get_exchanges_tickers_by_id.assert_not_called()
        self.binance.get_klines.assert_not_called()
        self.assertFalse((self.folder / "assets.csv").exists())

    def test_ambiguous_theme_pair_is_rejected(self):
        self._set_theme(
            "as_of,theme,coin_id,pair\n"
            "2026-02-28,demo,bitcoin,BTCUSDT\n"
            "2026-02-28,demo,ethereum,BTCUSDT\n"
        )
        with self.assertRaisesRegex(DataError, "pair"):
            run_backtest(self.config)
        self.binance.get_klines.assert_not_called()

    def test_previous_download_is_preserved(self):
        self.folder.mkdir()
        original = self.folder / "prices.csv"
        original.write_text("existing prices", encoding="utf-8")
        with self.assertRaisesRegex(DataError, "replay"):
            run_backtest(self.config)
        self.assertEqual(original.read_text(encoding="utf-8"), "existing prices")

    def test_out_of_window_market_cap_fails_without_network(self):
        self.config.update(start="2025-03-01", end="2025-03-03")
        with self.assertRaisesRegex(DataError, "365-day"):
            run_backtest(self.config)
        self.cg.get_exchanges_tickers_by_id.assert_not_called()
        self.binance.get_klines.assert_not_called()
        self.assertFalse(self.folder.exists())

    def test_unfinished_utc_day_fails_before_download(self):
        self.config["end"] = "2026-03-10"
        with self.assertRaisesRegex(DataError, "completed UTC day"):
            run_backtest(self.config)
        self.cg.get_exchanges_tickers_by_id.assert_not_called()
        self.binance.get_klines.assert_not_called()

    @patch("src.data.coingecko.sleep")
    def test_late_listing_without_caps_does_not_block_initial_allocation(self, sleep):
        self.binance.get_klines.side_effect = [
            [candle("2026-01-01", 100)], [candle("2026-03-02", 100)],
        ]
        self.binance.get_historical_klines.side_effect = [
            [candle("2026-02-28", 100), candle("2026-03-01", 100),
             candle("2026-03-02", 110), candle("2026-03-03", 99)],
            [candle("2026-03-02", 100), candle("2026-03-03", 100)],
        ]
        self.cg.get_coin_market_chart_by_id.return_value = {
            "market_caps": [[milliseconds("2026-02-27"), 300]]
        }
        live = run_backtest(self.config)
        self.assertEqual(live.target_weights.columns.tolist(), ["bitcoin"])
        self.cg.get_coin_market_chart_by_id.assert_called_once_with("bitcoin", "usd", 365)
        replay = run_backtest({**self.config, "source": "csv"})
        pd.testing.assert_series_equal(live.track_record, replay.track_record, check_exact=True)

    @patch("src.data.coingecko.sleep")
    def test_late_listing_enters_at_first_eligible_decision(self, sleep):
        self.config["frequency"] = "daily"
        self.binance.get_klines.side_effect = [
            [candle("2026-01-01", 100)], [candle("2026-03-02", 100)],
        ]
        self.binance.get_historical_klines.side_effect = [
            [candle("2026-02-28", 100), candle("2026-03-01", 100),
             candle("2026-03-02", 110), candle("2026-03-03", 99)],
            [candle("2026-03-02", 100), candle("2026-03-03", 100)],
        ]
        self.cg.get_coin_market_chart_by_id.side_effect = [
            {"market_caps": [[milliseconds(day), 300]
                             for day in ("2026-02-27", "2026-02-28", "2026-03-01")]},
            {"market_caps": [[milliseconds("2026-03-01"), 100]]},
        ]
        live = run_backtest(self.config)
        self.assertEqual(live.target_weights["ethereum"].tolist(), [0, 0, 0.25])

    def test_old_period_is_allowed_for_price_only_rules(self):
        self.config.update(start="2025-03-01", end="2025-03-03")
        self.config["strategy"] = {
            "signal": {"name": "momentum", "days": 1},
            "top_n": 2, "weighting": {"name": "equal"},
        }
        self.binance.get_klines.return_value = [candle("2025-01-01", 100)]
        self.binance.get_historical_klines.side_effect = None
        self.binance.get_historical_klines.return_value = [
            candle(str(day.date()), 100 + i)
            for i, day in enumerate(pd.date_range("2025-02-27", "2025-03-03"))
        ]
        result = run_backtest(self.config)
        self.assertEqual(result.target_weights.iloc[0].tolist(), [0.5, 0.5])
        self.cg.get_coin_market_chart_by_id.assert_not_called()
