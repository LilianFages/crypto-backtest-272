"""Offline checks for theme collection. No network calls or delays."""

from unittest import TestCase
from unittest.mock import patch

from requests.exceptions import Timeout

from src.data.coingecko import CoinGecko
from src.exceptions import DataError


class TestThemes(TestCase):
    def setUp(self):
        client = patch("src.data.coingecko.CoinGeckoAPI")
        self.api = client.start().return_value
        self.addCleanup(client.stop)
        delay = patch("src.data.coingecko.sleep")
        delay.start()
        self.addCleanup(delay.stop)
        self.api.get_coins_categories_list.return_value = [
            {"category_id": "layer-1", "name": "Layer 1 (L1)"}
        ]
        self.provider = CoinGecko()

    def test_category_mapping(self):
        self.assertEqual(self.provider.categories(), {"layer-1": "Layer 1 (L1)"})

    def test_unknown_theme_does_not_trigger_a_market_request(self):
        with self.assertRaisesRegex(DataError, "Unknown"):
            self.provider.theme_members("wrong-id")
        self.api.get_coins_markets.assert_not_called()

    def test_category_request_error_keeps_the_cause(self):
        self.api.get_coins_categories_list.side_effect = Timeout("Unavailable")
        with self.assertRaises(DataError) as raised:
            self.provider.categories()
        self.assertIsInstance(raised.exception.__cause__, Timeout)

    def test_second_page_and_duplicate_ids(self):
        page = [{"id": f"coin_{i}"} for i in range(250)]
        self.api.get_coins_markets.side_effect = [page, [{"id": "coin_249"}, {"id": "solana"}]]
        members = self.provider.theme_members("layer-1")
        self.assertEqual(len(members), 251)
        self.assertIn("solana", members)
        self.assertEqual(self.api.get_coins_markets.call_args.kwargs["page"], 2)

    def test_repeated_full_page_stops_pagination(self):
        self.api.get_coins_markets.return_value = [{"id": f"coin_{i}"} for i in range(250)]
        with self.assertRaisesRegex(DataError, "Repeated"):
            self.provider.theme_members("layer-1")

    def test_intersection_ignores_outside_assets_and_current_caps(self):
        self.api.get_coins_markets.return_value = [
            {"id": "bitcoin", "market_cap": 1}, {"id": "solana", "market_cap": 999}
        ]
        self.api.get_exchanges_tickers_by_id.return_value = {"tickers": [
            {"coin_id": "bitcoin", "base": "BTC", "target": "USDT"},
            {"coin_id": "usd-coin", "base": "USDC", "target": "USDT"},
        ]}
        frame = self.provider.theme_snapshot("layer-1", ["bitcoin", "usd-coin"])
        self.assertEqual(frame["coin_id"].tolist(), ["bitcoin"])
        self.assertEqual(frame["pair"].tolist(), ["BTCUSDT"])
        self.assertNotIn("market_cap", frame.columns)
        self.api.get_coin_market_chart_by_id.assert_not_called()

    def test_layer_one_in_a_four_coin_universe(self):
        coins = ["bitcoin", "ethereum", "solana", "usd-coin"]
        page = [{"id": "bitcoin"}, {"id": "ethereum"}]
        page += [{"id": f"other_{i}"} for i in range(248)]
        self.api.get_coins_markets.side_effect = [page, [{"id": "solana"}]]
        self.api.get_exchanges_tickers_by_id.return_value = {"tickers": [
            {"coin_id": coin, "base": base, "target": "USDT"}
            for coin, base in zip(coins, ["BTC", "ETH", "SOL", "USDC"])
        ]}
        frame = self.provider.theme_snapshot("layer-1", coins)
        self.assertEqual(frame["pair"].tolist(), ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
        self.assertEqual(frame["as_of"].nunique(), 1)

    def test_missing_id_is_not_silently_discarded(self):
        self.api.get_coins_markets.return_value = [{"symbol": "btc"}]
        with self.assertRaisesRegex(DataError, "Missing coin ID"):
            self.provider.theme_members("layer-1")
