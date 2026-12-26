"""Measure sensitivity to the lookback and the rebalancing frequency."""

import argparse
from math import isfinite
from pathlib import Path

import pandas as pd
from matplotlib.ticker import PercentFormatter

from examples.plots import COLORS, label, plt, save
from examples.quant import compare, real_study_config
from src.exceptions import ConfigError, DataError

FREQUENCIES = ("weekly", "monthly")


def analyze(config: dict, windows: tuple[int, ...], top_n: int):
    """Compare every parameter combination on the same local dataset.

    One common eligibility threshold prevents changes in the candidate
    universe caused solely by the length of the estimation window.
    The market index has no lookback, so retain it once per frequency.
    """
    if not windows or any(type(days) is not int or days < 2 for days in windows):
        raise ConfigError("Lookbacks must contain at least two daily returns")
    if len(set(windows)) != len(windows):
        raise ConfigError("Lookbacks must be distinct")
    if config["source"] != "csv":
        raise ConfigError("Sensitivity requires one saved CSV dataset")

    common_history = max(config.get("min_history", 1), max(windows) + 1)
    rows, curves = [], {}
    for frequency in FREQUENCIES:
        common = {**config, "min_history": common_history, "frequency": frequency}
        for i, days in enumerate(windows):
            results = compare(common, days, top_n)
            market_return = results["market"].metrics["total_return"]
            for name, result in results.items():
                if name == "market" and i != 0:
                    continue
                window = 0 if name == "market" else days
                metrics = result.metrics
                rows.append({
                    "frequency": frequency,
                    "window_days": window,
                    "strategy": name,
                    **metrics,
                    "excess_return": metrics["total_return"] - market_return,
                    "annualized_turnover": result.annualized_turnover,
                    "total_cost": result.total_cost,
                    "rebalances": len(result.target_weights) - 1,
                    "transaction_cost_bps": config.get("transaction_cost_bps", 0.0),
                    "start": config["start"], "end": config["end"],
                    "top_n": top_n,
                    "min_history": common_history,
                })
                key = f"{frequency}_{name}" if window == 0 else f"{frequency}_{name}_{days}d"
                curves[key] = result.track_record

    return pd.DataFrame(rows), pd.DataFrame(curves)


def plot_sensitivity(summary: pd.DataFrame, path: Path):
    """Compare returns relative to the market and turnover on common scales."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), sharex=True, sharey="row",
                             layout="constrained")
    strategies = summary.loc[summary["window_days"] > 0, "strategy"].unique()
    metrics = ("excess_return", "annualized_turnover")
    for col, frequency in enumerate(FREQUENCIES):
        subset = summary[summary["frequency"] == frequency]
        market = subset[subset["strategy"] == "market"].iloc[0]
        axes[0, col].set_title("Hebdomadaire" if frequency == "weekly" else "Mensuel",
                               fontweight="bold")
        for row, metric in enumerate(metrics):
            ax = axes[row, col]
            for i, name in enumerate(strategies):
                series = subset[subset["strategy"] == name].sort_values("window_days")
                ax.plot(series["window_days"], series[metric], color=COLORS[i + 1],
                        marker="o", linestyle="--" if name.endswith("_equal") else "-",
                        linewidth=1.6, label=label(name))
            ax.axhline(market[metric], color=COLORS[0], linewidth=1.3, linestyle=":",
                       label=label("market"))
            ax.set_xticks(sorted(subset.loc[subset["window_days"] > 0, "window_days"].unique()))
            ax.yaxis.set_major_formatter(PercentFormatter(1))
            ax.grid(alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
            if row == 1:
                ax.set_xlabel("Fenêtre d'estimation (jours)")

    axes[0, 0].set_ylabel("Écart de rendement au marché (pp)")
    # The upper row shows percentage-point differences, not relative returns.
    for ax in axes[0]:
        ax.yaxis.set_major_formatter(PercentFormatter(1, symbol=""))
    axes[1, 0].set_ylabel("Turnover annualisé")
    handles, names = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, names, fontsize=9, loc="outside lower center", ncol=3, frameon=False)
    fee = summary["transaction_cost_bps"].iloc[0]
    start, end = summary[["start", "end"]].iloc[0]
    fig.suptitle(f"Sensibilité des stratégies | coût : {fee:g} points de base\n{start} – {end}",
                 fontsize=15, fontweight="bold")
    save(fig, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Use the saved 2026 market dataset")
    parser.add_argument("--cost-bps", type=float, default=0.0)
    args = parser.parse_args()
    if not isfinite(args.cost_bps) or not 0 <= args.cost_bps < 10_000:
        parser.error("--cost-bps must be in [0, 10000)")

    if args.real:
        config = real_study_config()
        windows, top_n, tag = (7, 14, 30), 3, "2026"
        directory = Path(config["directory"])
        if not all((directory / filename).is_file()
                   for filename in ("assets.csv", "prices.csv", "caps.csv")):
            raise DataError("Missing real dataset. Restore data/quant_2026 or run examples.quant --real first.")
    else:
        config = {
            "start": "2026-02-28", "end": "2026-03-15",
            "directory": "examples/data", "source": "csv",
            "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        }
        windows, top_n, tag = (2, 3, 7), 2, "demo"
        print("Short offline demonstration with synthetic data.")
    config = {**config, "source": "csv", "transaction_cost_bps": args.cost_bps}
    print(f"{config['start']} to {config['end']} | Top {top_n} | {windows} days"
          f" | Weekly and monthly | {args.cost_bps:g} bps", flush=True)
    summary, curves = analyze(config, windows, top_n)
    output = Path(f"outputs/sensitivity_{tag}_{args.cost_bps:g}bps")
    output.mkdir(parents=True, exist_ok=True)
    summary.to_csv(output / "summary.csv", index=False)
    curves.to_csv(output / "track_records.csv", index_label="date")
    plot_sensitivity(summary, output / "sensitivity.png")
    columns = ["frequency", "window_days", "strategy", "total_return",
               "excess_return", "sharpe", "annualized_turnover", "rebalances"]
    print(summary[columns].to_string(index=False, formatters={
        "window_days": lambda value: str(value) if value else "-",
        "total_return": "{:.2%}".format,
        "excess_return": lambda value: f"{100 * value:+.2f} pp",
        "annualized_turnover": "{:.2%}".format,
        "sharpe": "{:.2f}".format,
    }))
    print(f"Results saved in {output}")


if __name__ == "__main__":
    main()
