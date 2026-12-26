"""Compare four long-only strategies with a capped market index."""

import argparse
from math import isfinite
from pathlib import Path

import pandas as pd

from src import BacktestResult, run_backtest


def real_study_config(directory=Path("data/quant_2026")):
    directory = Path(directory)
    return {
        "start": "2026-02-01", "end": "2026-11-30",
        "directory": directory, "source": "csv" if any(directory.glob("*.csv")) else "api",
        "universe": {"coins": ["bitcoin", "ethereum", "solana", "ripple", "binancecoin", "dogecoin"]},
        "frequency": "weekly", "min_history": 31,
    }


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


def cost_impact(gross, net) -> pd.DataFrame:
    return pd.DataFrame({
        name: {
            "gross_return": gross[name].metrics["total_return"],
            "net_return": result.metrics["total_return"],
            "return_drag": gross[name].metrics["total_return"] - result.metrics["total_return"],
            "annualized_turnover": result.annualized_turnover,
            "total_cost": result.total_cost,
        }
        for name, result in net.items()
    }).T


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Use the 2026 market data set")
    parser.add_argument("--cost-bps", type=float, default=0.0,
                        help="Also compare net returns with this cost per unit of one-way turnover")
    args = parser.parse_args()
    if not isfinite(args.cost_bps) or not 0 <= args.cost_bps < 10_000:
        parser.error("--cost-bps must be in [0, 10000)")
    if args.real:
        config = real_study_config()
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

    if args.cost_bps > 0:
        net_config = {**config, "source": "csv", "transaction_cost_bps": args.cost_bps}
        net = compare(net_config, days, top_n)
        net_output = output.with_name(f"{output.name}_net_{args.cost_bps:g}bps")
        export(net, net_output)
        impact = cost_impact(results, net)
        impact.to_csv(net_output / "cost_impact.csv", index_label="strategy")
        formats = {column: "{:.2%}".format for column in impact.columns}
        formats["return_drag"] = lambda value: f"{100 * value:.2f} pp"
        formats["total_cost"] = "{:.4f}".format
        print(f"\nCost of {args.cost_bps:g} bps per unit of one-way turnover:")
        print(impact.to_string(formatters=formats))
        print(f"Net results saved in {net_output}")


if __name__ == "__main__":
    main()
