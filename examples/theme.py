"""Record today's Layer 1 membership within a small, explicit Binance universe."""

from contextlib import closing
from pathlib import Path

import pandas as pd

from src.data.coingecko import CoinGecko


def main():
    theme = "layer-1"
    coins = ["bitcoin", "ethereum", "solana", "usd-coin"]
    path = Path("data/theme_demo/themes.csv")
    print(f"Checking {theme} within {coins}. CoinGecko calls are spaced out.", flush=True)

    provider = CoinGecko()
    with closing(provider.client.session):
        snapshot = provider.theme_snapshot(theme, coins)
    print(snapshot.to_string(index=False))

    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        history = pd.read_csv(path, dtype=str)
        today = snapshot["as_of"].iloc[0]
        if ((history["as_of"] == today) & (history["theme"] == theme)).any():
            print(f"Today's snapshot is already saved in {path}.")
            return
    snapshot.to_csv(path, mode="a", index=False, header=not path.exists())
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
