"""Universes: the coins among which a strategy can choose."""

import functools
import warnings
from abc import ABC, abstractmethod
from fnmatch import fnmatch
from pathlib import Path

import pandas as pd

from crypto_backtest.data.coingecko import CoinGecko
from crypto_backtest.exceptions import BiasWarning, ConfigError, DataError


@functools.lru_cache  # The same warning is only shown once, even with several backtests.
def warn_survivorship_bias(universe: str, observed_date: str) -> None:
    """Remind the user that the coins of the past are not known."""
    warnings.warn(f"Universe {universe!r} observed on {observed_date}: coins that disappeared before "
                  "are missing (survivorship bias).", BiasWarning, stacklevel=2)


class Universe(ABC):
    """Group of coins, identified by their CoinGecko IDs."""

    # If a coin has unusable data: True = raise an error, False = leave it out.
    all_coins_required = False

    @abstractmethod
    def find_pairs(self, gecko: CoinGecko) -> dict[str, str]:
        """Return the coins to download, with their Binance pair."""

    @abstractmethod
    def read_coins(self, directory: Path) -> list[str]:
        """Return the coins of a data set already downloaded."""


class CoinList(Universe):
    """Coins chosen one by one by the user."""

    all_coins_required = True

    def __init__(self, coins: list[str]):
        if not coins or len(set(coins)) != len(coins):
            raise ConfigError("coins must be a list of distinct CoinGecko IDs")
        self.coins = coins

    def find_pairs(self, gecko: CoinGecko) -> dict[str, str]:
        """Return the pair of each coin of the list."""
        pairs = gecko.usdt_pairs(self.coins)
        return {coin: pairs[coin] for coin in self.coins}

    def read_coins(self, directory: Path) -> list[str]:
        """Return the list given by the user."""
        return self.coins


class ExchangeUniverse(Universe):
    """All the coins quoted in USDT on Binance on the day of the download.

    Coins that left Binance before that day are unknown: this is a survivorship bias.
    """

    def __init__(self, name: str, exclude: list[str]):
        self.name = name
        self.exclude = exclude  # Coin IDs. "*" replaces any characters.

    def is_excluded(self, coin: str) -> bool:
        """Return True if the user asked to leave this coin out."""
        return any(fnmatch(coin, pattern) for pattern in self.exclude)

    def find_pairs(self, gecko: CoinGecko) -> dict[str, str]:
        """Return the pair of each coin of the exchange."""
        return {coin: pair for coin, pair in gecko.usdt_pairs().items() if not self.is_excluded(coin)}

    def read_coins(self, directory: Path) -> list[str]:
        """Return the coins saved in universe.csv, and warn about the bias."""
        table = pd.read_csv(directory / "universe.csv")
        table = table[table["universe"] == self.name]
        if table.empty:
            raise DataError(f"{directory} does not contain the universe {self.name!r}")
        warn_survivorship_bias(self.name, table["observed_date"].iloc[0])
        return [coin for coin in table["coin_id"] if not self.is_excluded(coin)]


class ThemeUniverse(ExchangeUniverse):
    """Coins of a CoinGecko category that are quoted in USDT on Binance."""

    def find_pairs(self, gecko: CoinGecko) -> dict[str, str]:
        """Return the pair of each coin of the theme."""
        members = gecko.theme_members(self.name)
        return {coin: pair for coin, pair in super().find_pairs(gecko).items() if coin in members}


def build_universe(config: dict) -> Universe:
    """Create the universe described in the configuration."""
    exclude = config.get("exclude", [])
    if "coins" in config:
        return CoinList(config["coins"])
    if "theme" in config:
        return ThemeUniverse(config["theme"], exclude)
    if config.get("exchange") == "binance":
        return ExchangeUniverse("binance", exclude)
    raise ConfigError("universe must contain 'coins', 'theme' or 'exchange': 'binance'")
