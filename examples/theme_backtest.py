"""Compare a capped thematic index with its equally weighted variant."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile

from src import run_backtest
from src.data.csv_source import CsvSource
from src.exceptions import DataError
from .quant import real_study_config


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


def fixed_layer_one_config(archive=Path("data/theme_demo"), directory=Path("data/quant_2026")):
    """Retrospective study of a basket chosen at its recorded observation date."""
    rows = CsvSource(archive).theme_rows("layer-1")
    observation = rows["as_of"].min()
    members = sorted(rows.loc[rows["as_of"] == observation, "coin_id"].tolist())
    config = real_study_config(directory)
    if not all((Path(directory) / file).exists() for file in ("assets.csv", "prices.csv", "caps.csv")):
        raise DataError("Run examples.quant --real first to prepare the market data")
    if not set(members).issubset(config["universe"]["coins"]):
        raise DataError("The recorded basket is not covered by the six-coin data set")
    # Explicit basket, with no fabricated historical theme snapshots.
    config.update(source="csv", universe={"coins": members})
    return config, observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--layer-1", action="store_true", help="Use the archived Layer 1 observations")
    mode.add_argument("--fixed-basket", action="store_true",
                      help="Retrospective study of the first observed Layer 1 basket (selection bias)")
    args = parser.parse_args()
    if args.layer_1:
        config = layer_one_config()
        theme = "layer-1"
    elif args.fixed_basket:
        config, observation = fixed_layer_one_config()
        theme = "layer-1_fixed_basket"
        print(f"Retrospective study of the fixed Layer 1 basket observed on {observation.date()}.")
        print("Past theme membership is unknown; this study is subject to ex-post selection bias.")
        print(f"Coins: {config['universe']['coins']}")
    else:
        config = {
            "start": "2026-03-01", "end": "2026-03-15", "min_history": 3,
            "directory": "examples/data", "universe": {"theme": "demo_defi"}, "source": "csv",
        }
        theme = "demo_defi"
        print("Offline example with synthetic prices and compositions.")

    for weighting in ("market_cap", "equal"):
        strategy = {
            "signal": {"name": "market_cap"}, "top_n": 3,
            "weighting": {"name": weighting},
        }
        if weighting == "market_cap":
            # Use the same cap as the six-coin market benchmark in the retrospective study.
            strategy["constraints"] = [{"name": "max_weight", "limit": 0.50 if args.fixed_basket else 0.60}]
        print(f"\n{theme} | {weighting} | {config['source']}", flush=True)
        result = run_backtest({**config, "strategy": strategy, "frequency": "weekly"})
        print(result.target_weights.round(4).to_string(max_rows=8))
        print(result)
        result.to_csv(Path("outputs") / theme / weighting)
        config["source"] = "csv"  # Reuse the same prices and caps for both variants.


if __name__ == "__main__":
    main()
