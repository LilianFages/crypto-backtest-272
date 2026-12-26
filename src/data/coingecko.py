"""CoinGecko IDs, USDT pairs and historical market capitalisations."""

from time import monotonic, sleep

import pandas as pd
from pycoingecko import CoinGeckoAPI
from requests.exceptions import RequestException

from ..exceptions import DataError
from .market import positive_values


class CoinGecko:
    """One public client per collection. Space requests on the anonymous plan."""

    def __init__(self):
        self.client = CoinGeckoAPI(retries=2)
        self.client.request_timeout = 20
        self.next_request = 0.0

    def _call(self, method, *args, **kwargs):
        wait = self.next_request - monotonic()
        if wait > 0:
            sleep(wait)
        self.next_request = monotonic() + 12.5
        try:
            return method(*args, **kwargs)
        except (ValueError, RequestException) as error:
            raise DataError(f"CoinGecko request failed for {args[0]}: {error}") from error

    def pairs_for(self, coins: list[str]) -> dict[str, str]:
        """Resolve CoinGecko IDs to Binance spot pairs, one page at a time."""
        pairs = {}
        page = 1
        previous_page = None
        while len(pairs) < len(coins):
            response = self._call(self.client.get_exchanges_tickers_by_id, "binance", page=page)
            tickers = response["tickers"]
            signature = [(t.get("coin_id"), t["base"], t["target"]) for t in tickers]
            if signature == previous_page:
                raise DataError(f"Repeated CoinGecko ticker page {page}")
            for coin, base, quote in signature:
                if coin in coins and quote == "USDT":
                    pair = base + quote
                    if coin in pairs and pairs[coin] != pair:
                        raise DataError(f"Ambiguous Binance pair for {coin}")
                    pairs[coin] = pair
            if len(tickers) < 100:
                break
            previous_page = signature
            page += 1

        missing = sorted(set(coins) - pairs.keys())
        if missing:
            raise DataError(f"No Binance USDT pair found for {missing}")
        if len(set(pairs.values())) != len(pairs):
            raise DataError("A Binance pair was matched to several CoinGecko IDs")
        return pairs

    def market_caps(self, coin: str, first_day, end) -> pd.DataFrame:
        """Use completed daily UTC observations. Allow one day for publication."""
        response = self._call(self.client.get_coin_market_chart_by_id, coin, "usd", 365)
        caps = pd.DataFrame(response["market_caps"], columns=["timestamp", "cap_usd"])
        stamps = pd.to_datetime(caps["timestamp"], unit="ms", utc=True).dt.tz_localize(None)
        # The last point can be an intraday observation. It is not a daily close.
        caps = caps[stamps == stamps.dt.normalize()].copy()
        caps["observed_date"] = stamps.loc[caps.index]
        caps["available_date"] = caps["observed_date"] + pd.Timedelta(days=1)
        caps = caps[caps["available_date"].between(first_day, end)]
        if caps.empty:
            raise DataError(f"No historical caps for {coin} in the 365-day window")
        if caps["available_date"].duplicated().any():
            raise DataError(f"Duplicate capitalisation for {coin}")
        caps["coin_id"] = coin
        caps["cap_usd"] = positive_values(caps["cap_usd"].astype(float), f"Market caps for {coin}")
        return caps[["available_date", "coin_id", "cap_usd", "observed_date"]]
