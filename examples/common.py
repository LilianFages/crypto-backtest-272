"""Settings shared by the studies."""

from pathlib import Path

# These tokens follow a currency, gold, a share or another coin: they are not independent coins.
EXCLUDED = [
    "*bstock*",  # Shares tokenized by Binance.
    "tether", "usd-coin", "dai", "ethena-usde", "usds", "first-digital-usd", "true-usd",
    "paypal-usd", "usd1-wlfi", "ripple-usd", "bfusd", "usdd", "frax", "euro-coin", "eurite",
    "united-stables", "straitsx-xusd", "kyrgyz-som-stablecoin", "pax-gold", "tether-gold",
    "wrapped-bitcoin", "wrapped-beacon-eth", "staked-ether", "binance-staked-sol",
]


def study_config(directory: str, universe: dict) -> dict:
    """Return the configuration of a study, without its strategy.

    The data are downloaded if the folder does not contain them yet.
    """
    already_downloaded = (Path(directory) / "assets.csv").exists()
    return {
        "start": "2026-02-01",
        "end": "2026-11-30",
        "source": "csv" if already_downloaded else "api",
        "directory": directory,
        "universe": {**universe, "exclude": EXCLUDED},
        "frequency": "weekly",
        "min_history": 31,
        "transaction_cost_bps": 20,
    }


def market_config() -> dict:
    """Return the configuration of the study on all the coins of Binance."""
    return study_config("data/market_2026", {"exchange": "binance"})
