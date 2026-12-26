"""Download three USDT pairs, then replay the identical scenario from local CSV."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from crypto_backtest import run_backtest


def main():
    now = datetime.now(timezone.utc)
    end = now.date() - timedelta(days=1)
    directory = Path("data") / now.strftime("%Y%m%dT%H%M%SZ")
    config = {
        "start": (end - timedelta(days=29)).isoformat(),
        "end": end.isoformat(),
        "source": "api",
        "directory": directory.as_posix(),
        "universe": {"coins": ["bitcoin", "ethereum", "solana"]},
        "frequency": "weekly",
        "min_history": 30,
        "strategy": {
            "signal": {"name": "market_cap"},
            "top_n": 3,
            "weighting": {"name": "market_cap"},
            "constraints": [{"name": "max_weight", "limit": 0.60}],
        },
    }

    print(f"Downloading to {directory}. CoinGecko calls are spaced out.", flush=True)
    live = run_backtest(config)
    replay_config = {**config, "source": "csv"}
    (directory / "replay.json").write_text(json.dumps(replay_config, indent=2), encoding="utf-8")
    replay = run_backtest(replay_config)

    pd.testing.assert_series_equal(live.track_record, replay.track_record, check_exact=True)
    pd.testing.assert_frame_equal(live.target_weights, replay.target_weights, check_exact=True)
    pd.testing.assert_frame_equal(live.effective_weights, replay.effective_weights, check_exact=True)
    pd.testing.assert_series_equal(pd.Series(live.metrics), pd.Series(replay.metrics), check_exact=True)

    live.to_csv(Path("outputs") / directory.name)
    print("CSV replay matches the API run.")
    print(live)


if __name__ == "__main__":
    main()
