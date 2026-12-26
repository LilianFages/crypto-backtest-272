"""Compare four long-only strategies with a capped market index."""

import argparse
from pathlib import Path

import pandas as pd

from src import BacktestResult, run_backtest


def compare(config: dict, days: int, top_n: int) -> dict[str, BacktestResult]:
    """Use one calendar, the same eligible universe and one set of prices."""
    # The benchmark collects all prices needed for the L daily returns.
    minimum = max(config.get("min_history", 1), days + 1)
    common = {**config, "min_history": minimum}
    market = {
        "signal": {"name": "market_cap"},
        "top_n": top_n,
        "weighting": {"name": "market_cap"},
        "constraints": [{"name": "max_weight", "limit": 0.50}],
    }
    results = {"market": run_backtest({**common, "strategy": market})}

    # When the first run used the API, it also saved the data in CSV.
    for signal in ("momentum", "low_vol"):
        for weighting in ("equal", "inverse_vol"):
            rule = {"name": weighting}
            if weighting == "inverse_vol":
                rule["days"] = days
            strategy = {
                "signal": {"name": signal, "days": days},
                "top_n": top_n,
                "weighting": rule,
            }
            name = f"{signal}_{weighting}"
            results[name] = run_backtest({**common, "source": "csv", "strategy": strategy})
    return results


def export(results: dict[str, BacktestResult], directory: Path) -> pd.DataFrame:
    directory.mkdir(parents=True, exist_ok=True)
    for name, result in results.items():
        result.to_csv(directory / name)

    curves = pd.DataFrame({name: result.track_record for name, result in results.items()})
    curves.to_csv(directory / "track_records.csv", index_label="date")
    summary = pd.DataFrame({name: result.metrics for name, result in results.items()}).T
    summary.to_csv(directory / "summary.csv", index_label="strategy")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Use the 2026 market data set")
    args = parser.parse_args()
    if args.real:
        directory = Path("data/quant_2026")
        config = {
            "start": "2026-02-01", "end": "2026-11-30",
            "directory": directory, "source": "csv" if any(directory.glob("*.csv")) else "api",
            "universe": {"coins": ["bitcoin", "ethereum", "solana", "ripple", "binancecoin", "dogecoin"]},
            "frequency": "weekly",
        }
        days, top_n = 30, 3
        output = Path("outputs/quant_2026")
        if config["source"] == "api":
            print("Downloading once from CoinGecko and Binance. Allow a few minutes.", flush=True)
    else:
        config = {
            "start": "2026-03-01", "end": "2026-03-15",
            "directory": "examples/data", "source": "csv",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
            "frequency": "weekly",
        }
        days, top_n = 3, 2
        output = Path("outputs/quant_demo")
        print("Offline example with synthetic prices and capitalisations.")

    results = compare(config, days, top_n)
    summary = export(results, output)
    print(f"{config['start']} to {config['end']} | Top {top_n} | {days} daily returns | Weekly")
    formats = {column: "{:.2%}".format for column in summary.columns}
    formats["sharpe"] = "{:.2f}".format
    print(summary.to_string(formatters=formats))
    print(f"Results saved in {output}")


if __name__ == "__main__":
    main()
