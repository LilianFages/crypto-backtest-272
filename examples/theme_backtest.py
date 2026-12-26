"""Compare a capped thematic index with its equally weighted variant."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile

from src import run_backtest
from src.data.csv_source import CsvSource
from src.exceptions import DataError


def layer_one_config():
    archive = Path("data/theme_demo")
    rows = CsvSource(archive).theme_rows("layer-1")
    start = rows["as_of"].min().date() + timedelta(days=1)
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    if (end - start).days < 2:
        ready = start + timedelta(days=3)
        raise DataError(f"Need three completed days after the first snapshot. Try from {ready} UTC.")

    # Keep the observation archive separate from each reproducible data set.
    directory = Path("data/layer-1") / f"{start}_{end}"
    directory.mkdir(parents=True, exist_ok=True)
    if not (directory / "themes.csv").exists():
        copyfile(archive / "themes.csv", directory / "themes.csv")
    return {
        "start": start.isoformat(), "end": end.isoformat(), "min_history": 30,
        "directory": directory, "universe": {"theme": "layer-1"},
        "source": "csv" if (directory / "prices.csv").exists() else "api",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer-1", action="store_true", help="Use the archived Layer 1 observations")
    args = parser.parse_args()
    if args.layer_1:
        config = layer_one_config()
    else:
        config = {
            "start": "2026-03-01", "end": "2026-03-15", "min_history": 3,
            "directory": "examples/data", "universe": {"theme": "demo_defi"}, "source": "csv",
        }
        print("Offline example with synthetic prices and compositions.")

    theme = config["universe"]["theme"]
    for weighting in ("market_cap", "equal"):
        strategy = {
            "signal": {"name": "market_cap"}, "top_n": 3,
            "weighting": {"name": weighting},
        }
        if weighting == "market_cap":
            strategy["constraints"] = [{"name": "max_weight", "limit": 0.60}]
        print(f"\n{theme} | {weighting} | {config['source']}", flush=True)
        result = run_backtest({**config, "strategy": strategy, "frequency": "weekly"})
        print(result.target_weights.round(4))
        print(result)
        result.to_csv(Path("outputs") / theme / weighting)
        config["source"] = "csv"  # Reuse the same prices and caps for both variants.


if __name__ == "__main__":
    main()
