"""Draw the charts of a study: python -m examples.plots outputs/quant_2026"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter

LABELS = {
    "market": "Indice de marché",
    "momentum_equal": "Momentum, équipondéré",
    "momentum_inverse_vol": "Momentum, inverse vol.",
    "low_vol_equal": "Low vol., équipondéré",
    "low_vol_inverse_vol": "Low vol., inverse vol.",
    "market_cap": "Pondéré par la capitalisation",
    "equal": "Équipondéré",
}
MAX_COINS = 10  # Number of coins shown in the weights chart. The others are grouped.


def load_results(directory: Path, filename: str, dates: bool = True) -> dict[str, pd.DataFrame]:
    """Read one file of each strategy of the study. The first column contains dates or names."""
    paths = sorted(directory.glob(f"*/{filename}"), key=lambda path: list(LABELS).index(path.parent.name))
    return {LABELS[path.parent.name]: pd.read_csv(path, index_col=0, parse_dates=dates) for path in paths}


def plot_lines(curves: pd.DataFrame, title: str, path: Path, percent: bool = False) -> None:
    """Draw one line per strategy."""
    ax = curves.plot(figsize=(11, 5), title=title, xlabel="", linewidth=1.5)
    if percent:
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(alpha=0.3)
    ax.figure.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(ax.figure)


def plot_risk_return(metrics: pd.DataFrame, path: Path) -> None:
    """Draw one point per strategy: volatility and return."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for name, row in metrics.iterrows():
        ax.scatter(row["annualized_volatility"], row["annualized_return"], s=80, label=name)
    ax.set_title("Rendement et risque annualisés")
    ax.set_xlabel("Volatilité")
    ax.set_ylabel("Rendement")
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(alpha=0.3)
    ax.legend()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_weights(weights: dict[str, pd.DataFrame], path: Path) -> None:
    """Draw the daily weights, one chart per strategy."""
    fig, axes = plt.subplots(len(weights), 1, figsize=(11, 3 * len(weights)), layout="constrained")
    for ax, (name, table) in zip(axes, weights.items(), strict=True):
        largest = table.mean().nlargest(MAX_COINS).index
        shown = table[largest].assign(autres=table.drop(columns=largest).sum(axis=1))
        colors = [*plt.get_cmap("tab20").colors[:len(largest)], "lightgrey"]
        ax.stackplot(shown.index, shown.T, labels=shown.columns, colors=colors)
        ax.set_title(name)
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), fontsize=8)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def make_plots(directory: Path) -> Path:
    """Draw the four charts of a study and return their folder."""
    track_records = load_results(directory, "track_record.csv")
    if not track_records:
        raise SystemExit(f"No result in {directory}: run the study first")
    curves = pd.DataFrame({name: table["base_100"] for name, table in track_records.items()})
    metrics = load_results(directory, "metrics.csv", dates=False)
    metrics = pd.DataFrame({name: table["value"] for name, table in metrics.items()}).T

    figures = directory / "figures"
    figures.mkdir(exist_ok=True)
    plot_lines(curves, "Performance (base 100)", figures / "performance.png")
    drawdowns = curves / curves.cummax() - 1
    plot_lines(drawdowns, "Baisse depuis le plus haut", figures / "drawdowns.png", percent=True)
    plot_risk_return(metrics, figures / "risk_return.png")
    plot_weights(load_results(directory, "effective_weights.csv"), figures / "weights.png")
    return figures


def main() -> None:
    """Draw the charts of the folder given in the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="folder of results, such as outputs/quant_2026")
    print(f"Charts saved in {make_plots(parser.parse_args().directory)}")


if __name__ == "__main__":
    main()
