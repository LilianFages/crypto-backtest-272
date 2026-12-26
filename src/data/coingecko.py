"""CoinGecko IDs, thematic universes, USDT pairs and historical capitalisations."""

from datetime import datetime, timezone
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
            context = kwargs.get("category") or (args[0] if args else "categories")
            raise DataError(f"CoinGecko request failed for {context}: {error}") from error

    def categories(self) -> dict[str, str]:
        """Map each CoinGecko category ID to its display name."""
        rows = self._call(self.client.get_coins_categories_list)
        if not isinstance(rows, list) or not rows:
            raise DataError("Missing CoinGecko categories")
        try:
            categories = {row["category_id"]: row["name"] for row in rows}
        except (KeyError, TypeError) as error:
            raise DataError("Invalid CoinGecko category") from error
        if any(not isinstance(key, str) or not key.strip()
               or not isinstance(name, str) or not name.strip()
               for key, name in categories.items()):
            raise DataError("Invalid CoinGecko category")
        return categories

    def theme_members(self, theme: str) -> set[str]:
        """Collect today's member IDs. Current market caps are deliberately ignored."""
        if theme not in self.categories():
            raise DataError(f"Unknown CoinGecko category: {theme}")

        members = set()
        page = 1
        page_size = 250
        while True:
            rows = self._call(
                self.client.get_coins_markets, "usd", category=theme,
                order="id_asc", per_page=page_size, page=page,
            )
            if not isinstance(rows, list):
                raise DataError(f"Invalid market data for {theme}")
            if any(not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]
                   for row in rows):
                raise DataError(f"Missing coin ID for {theme} on page {page}")
            ids = {row["id"] for row in rows}
            if len(rows) == page_size and ids.issubset(members):
                raise DataError(f"Repeated page {page} for {theme}")
            members.update(ids)
            if len(rows) < page_size:
                break
            page += 1

        if not members:
            raise DataError(f"No members found for {theme}")
        return members

    def pairs_for(self, coins: list[str]) -> dict[str, str]:
        """Resolve CoinGecko IDs to Binance spot pairs, one page at a time."""
        pairs = {}
        page = 1
        seen_pages = set()
        while len(pairs) < len(coins):
            response = self._call(self.client.get_exchanges_tickers_by_id, "binance", page=page)
            tickers = response.get("tickers") if isinstance(response, dict) else None
            if not isinstance(tickers, list):
                raise DataError(f"Invalid CoinGecko ticker page {page}")
            try:
                signature = [(t.get("coin_id"), t["base"], t["target"]) for t in tickers]
                if any((coin is not None and not isinstance(coin, str))
                       or not isinstance(base, str) or not base
                       or not isinstance(quote, str) or not quote
                       for coin, base, quote in signature):
                    raise ValueError("Invalid coin ID, base or quote")
            except (KeyError, TypeError, AttributeError, ValueError) as error:
                raise DataError(f"Invalid CoinGecko ticker on page {page}: {error}") from error

            # A set of ticker tuples detects a repeated page even if the order changes.
            page_ids = frozenset(signature)
            if page_ids in seen_pages:
                raise DataError(f"Repeated CoinGecko ticker page {page}")
            seen_pages.add(page_ids)
            for coin, base, quote in signature:
                if coin in coins and quote == "USDT":
                    pair = base + quote
                    if coin in pairs and pairs[coin] != pair:
                        raise DataError(f"Ambiguous Binance pair for {coin}")
                    pairs[coin] = pair
            if len(tickers) < 100:
                break
            page += 1

        missing = sorted(set(coins) - pairs.keys())
        if missing:
            raise DataError(f"No Binance USDT pair found for {missing}")
        if len(set(pairs.values())) != len(pairs):
            raise DataError("A Binance pair was matched to several CoinGecko IDs")
        return pairs

    def theme_snapshot(self, theme: str, coins: list[str]) -> pd.DataFrame:
        """Record today's members within an explicit Binance USDT universe."""
        members = self.theme_members(theme)
        pairs = self.pairs_for(coins)
        selected = sorted(members.intersection(pairs))
        if not selected:
            raise DataError(f"No {theme} member in this Binance universe")

        return pd.DataFrame({
            "as_of": datetime.now(timezone.utc).date().isoformat(),
            "theme": theme,
            "coin_id": selected,
            "pair": [pairs[coin] for coin in selected],
        })

    def market_caps(self, coin: str, first_day, end) -> pd.DataFrame:
        """Use completed daily UTC observations. Allow one day for publication."""
        response = self._call(self.client.get_coin_market_chart_by_id, coin, "usd", 365)
        try:
            caps = pd.DataFrame(response["market_caps"], columns=["timestamp", "cap_usd"])
            stamps = pd.to_datetime(caps["timestamp"], unit="ms", utc=True).dt.tz_localize(None)
            if stamps.isna().any():
                raise ValueError("Missing timestamp")
            caps["cap_usd"] = caps["cap_usd"].astype(float)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as error:
            raise DataError(f"Invalid historical caps for {coin}: {error}") from error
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
        caps["cap_usd"] = positive_values(caps["cap_usd"], f"Market caps for {coin}")
        return caps[["available_date", "coin_id", "cap_usd", "observed_date"]]
