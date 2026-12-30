"""Test the connection to Binance and CoinGecko with three coins over the last 30 days."""

from datetime import datetime, timedelta, timezone

from crypto_backtest import run_backtest
from crypto_backtest.cli import show_messages


def main() -> None:
    """Run the same backtest with the API, then with the CSV files that it created."""
    show_messages()
    now = datetime.now(timezone.utc)
    config = {
        "start": (now - timedelta(days=30)).strftime("%Y-%m-%d"),
        "end": (now - timedelta(days=1)).strftime("%Y-%m-%d"),
        "source": "api",
        "directory": f"data/live_{now:%Y%m%d_%H%M%S}",
        "universe": {"coins": ["bitcoin", "ethereum", "solana"]},
        "frequency": "weekly",
        "strategy": {
            "signal": {"name": "market_cap"},
            "top_n": 3,
            "weighting": {"name": "market_cap"},
            "constraints": [{"name": "max_weight", "limit": 0.60}],
        },
    }
    from_api = run_backtest(config)
    from_csv = run_backtest({**config, "source": "csv"})
    print(from_api)
    print(f"Same result with the CSV files: {from_api.value.equals(from_csv.value)}")


if __name__ == "__main__":
    main()
