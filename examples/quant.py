"""Compare a market index with four quantitative strategies."""

from pathlib import Path

import pandas as pd

from crypto_backtest import BacktestResult, run_backtest
from crypto_backtest.cli import show_messages
from examples.common import market_config

OUTPUT = Path("outputs/quant_2026")


def build_strategies(days: int, top_n: int, pool: int, max_weight: float) -> dict[str, dict]:
    """Return the configuration of each strategy, by name."""
    strategies = {
        "market": {
            "signal": {"name": "market_cap"},
            "top_n": top_n,
            "weighting": {"name": "market_cap"},
            "constraints": [{"name": "max_weight", "limit": max_weight}],
        }
    }
    for signal in ["momentum", "low_vol"]:
        for weighting in ["equal", "inverse_vol"]:
            strategies[f"{signal}_{weighting}"] = {
                "signal": {"name": signal, "days": days},
                "top_n": top_n,
                "weighting": {"name": weighting},
                "pool": pool,
            }
            if weighting == "inverse_vol":
                strategies[f"{signal}_{weighting}"]["weighting"]["days"] = days
    return strategies


def compare(config: dict, strategies: dict[str, dict]) -> dict[str, BacktestResult]:
    """Run each strategy with the same dates and the same coins."""
    config = dict(config)
    results = {}
    for name, strategy in strategies.items():
        results[name] = run_backtest({**config, "strategy": strategy})
        config["source"] = "csv"  # The first backtest may have downloaded the data.
    return results


def summarize(results: dict[str, BacktestResult]) -> pd.DataFrame:
    """Return the metrics of each strategy, one row per strategy."""
    return pd.DataFrame({name: result.metrics for name, result in results.items()}).T


def main() -> None:
    """Run the study, print the metrics and save the results."""
    show_messages()
    results = compare(market_config(), build_strategies(days=30, top_n=10, pool=50, max_weight=0.30))
    for name, result in results.items():
        result.to_csv(OUTPUT / name)
    summary = summarize(results)
    summary.to_csv(OUTPUT / "summary.csv", index_label="strategy")
    print(summary.round(3).to_string())
    print(f"Results saved in {OUTPUT}")


if __name__ == "__main__":
    main()
