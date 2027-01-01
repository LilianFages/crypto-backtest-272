"""Themes, Binance pairs and market caps from CoinGecko."""

import os
import time
from collections.abc import Callable, Iterator
from typing import Any

import pandas as pd
from pycoingecko import CoinGeckoAPI
from requests.exceptions import RequestException

from crypto_backtest.data.retry import retry
from crypto_backtest.exceptions import ApiError, DataError, RateLimitError

DELAY_WITHOUT_KEY = 12.5  # Seconds between two calls: about 5 calls per minute.
DELAY_WITH_KEY = 0.7      # Free Demo key: 100 calls per minute.
MARKETS_PER_PAGE = 250
TICKERS_PER_PAGE = 100


def read_api_key() -> str:
    """Return the key stored in the environment variable COINGECKO_API_KEY, or an empty text."""
    return os.environ.get("COINGECKO_API_KEY", "").strip()


class CoinGecko:
    """CoinGecko client that respects the call limit of the free plans.

    The key is optional. It only makes the downloads faster.
    """

    def __init__(self):
        self.client = CoinGeckoAPI()
        self.client.request_timeout = 20
        self.delay = DELAY_WITHOUT_KEY
        key = read_api_key()
        if key:
            self.client.session.headers["x-cg-demo-api-key"] = key
            self.delay = DELAY_WITH_KEY

    @retry(RateLimitError, attempts=4, wait=60)
    def call(self, method: Callable, *args: Any, **kwargs: Any) -> Any:
        """Call a method of the client, then wait to respect the call limit."""
        try:
            return method(*args, **kwargs)
        except (RequestException, ValueError) as error:
            if "429" in str(error):  # HTTP code for "too many requests".
                raise RateLimitError(f"CoinGecko call limit reached: {error}") from error
            raise ApiError(f"CoinGecko request failed: {error}") from error
        finally:
            time.sleep(self.delay)

    def themes(self) -> list[str]:
        """Return the IDs of all the CoinGecko categories."""
        return [category["category_id"] for category in self.call(self.client.get_coins_categories_list)]

    def theme_members(self, theme: str) -> set[str]:
        """Return the IDs of the coins of a category today."""
        if theme not in self.themes():
            raise DataError(f"Unknown CoinGecko theme: {theme}")
        members = set()
        page = 1
        while True:
            coins = self.call(self.client.get_coins_markets, "usd", category=theme,
                              order="id_asc", per_page=MARKETS_PER_PAGE, page=page)
            members.update(coin["id"] for coin in coins)
            if len(coins) < MARKETS_PER_PAGE:
                return members
            page += 1

    def binance_tickers(self, order: str) -> Iterator[dict]:
        """Yield the tickers quoted on Binance, page after page."""
        page = 1
        while True:
            response = self.call(self.client.get_exchanges_tickers_by_id, "binance", page=page, order=order)
            yield from response["tickers"]
            if len(response["tickers"]) < TICKERS_PER_PAGE:
                return
            page += 1

    def usdt_pairs(self, coins: list[str] | None = None) -> dict[str, str]:
        """Return the Binance pair of each coin, for example {"bitcoin": "BTCUSDT"}.

        :param coins: coins to look for, or None for all the coins quoted in USDT
        """
        # Large coins come first in one order. The other one is stable, to read all the pages.
        order = "base_target" if coins is None else "trust_score_desc"
        pairs = {}
        for ticker in self.binance_tickers(order):
            coin = ticker.get("coin_id")
            if ticker["target"] == "USDT" and coin and (coins is None or coin in coins):
                pairs[coin] = ticker["base"] + "USDT"
            if coins is not None and len(pairs) == len(coins):
                break
        missing = [coin for coin in coins or [] if coin not in pairs]
        if missing:
            raise DataError(f"No Binance USDT pair for {missing}")
        return pairs

    def market_caps(self, coin: str, first_day: pd.Timestamp, last_day: pd.Timestamp) -> pd.DataFrame:
        """Return the daily market caps of a coin, without any missing day.

        A market cap observed at midnight is only used one day later, to be sure that it was
        already published. CoinGecko keeps 365 days of history.
        """
        response = self.call(self.client.get_coin_market_chart_by_id, coin, "usd", 365)
        caps = pd.DataFrame(response["market_caps"], columns=["timestamp", "cap_usd"])
        observed = pd.to_datetime(caps["timestamp"], unit="ms")
        caps["available_date"] = observed + pd.Timedelta(days=1)
        caps["coin_id"] = coin

        is_midnight = observed == observed.dt.normalize()  # The last point is the current price.
        in_period = caps["available_date"].between(first_day, last_day)
        caps = caps[is_midnight & in_period & (caps["cap_usd"] > 0)]
        missing = pd.date_range(first_day, last_day).difference(caps["available_date"])
        if len(missing) > 0:
            raise DataError(f"Missing market cap for {coin} on {missing[0].date()}")
        return caps[["available_date", "coin_id", "cap_usd"]]
