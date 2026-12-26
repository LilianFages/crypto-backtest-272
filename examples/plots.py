"""Plot existing CSV backtest results without loading market data."""

import argparse
from math import ceil, isfinite
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # Export files, even on a computer without a graphical interface.
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import pandas as pd

from src.exceptions import DataError


LABELS = {
    "market": "Indice de marché",
    "momentum_equal": "Momentum · équipondéré",
    "momentum_inverse_vol": "Momentum · inverse vol.",
    "low_vol_equal": "Low vol. · équipondéré",
    "low_vol_inverse_vol": "Low vol. · inverse vol.",
    "market_cap": "Capitalisation",
    "equal": "Équipondéré",
    "thematic": "Indice thématique",
    "quant": "Quantitatif",
    "combined": "Combiné",
}
COLORS = ["#17365D", "#C65B25", "#E49C42", "#007F82", "#5099D2", "#785BA5"]
COIN_COLORS = ["#F19A2A", "#3276AE", "#1B9B83", "#7461AE", "#C76B68", "#7C8B99"]
TICKERS = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL",
           "binancecoin": "BNB", "dogecoin": "DOGE", "ripple": "XRP"}


def label(name):
    return LABELS.get(name, name.replace("_", " "))


def read_daily(path):
    frame = pd.read_csv(path, index_col="date", parse_dates=["date"]).astype(float)
    if (frame.empty or not isinstance(frame.index, pd.DatetimeIndex)
            or not frame.index.is_unique or not frame.index.is_monotonic_increasing):
        raise DataError(f"Invalid daily result: {path}")
    if not frame.apply(lambda column: column.map(isfinite)).all().all():
        raise DataError(f"Missing or invalid values in {path}")
    return frame


def load_results(directory: Path):
    """Read the standard BacktestResult.to_csv outputs for comparable scenarios."""
    directory = Path(directory)
    paths = [directory] if (directory / "track_record.csv").exists() else (
        sorted(path.parent for path in directory.glob("*/track_record.csv"))
    )
    paths.sort(key=lambda path: (list(LABELS).index(path.name)
                                 if path.name in LABELS else len(LABELS), path.name))
    if not paths:
        raise DataError(f"No backtest results in {directory}. Run a backtest first.")

    curves, metrics, weights = {}, {}, {}
    try:
        for path in paths:
            curve = read_daily(path / "track_record.csv")["base_100"]
            allocation = read_daily(path / "effective_weights.csv")
            stats = pd.read_csv(path / "metrics.csv", index_col="metric")["value"].astype(float)

            if ((curve <= 0).any() or abs(curve.iloc[0] - 100) > 1e-8
                    or not allocation.index.equals(curve.index)
                    or (allocation < -1e-10).any().any()
                    or (allocation.sum(axis=1).sub(1).abs() > 1e-8).any()):
                raise DataError(f"Invalid track record or effective weights in {path}")
            if curves and not curve.index.equals(next(iter(curves.values())).index):
                raise DataError("Comparison requires exactly the same dates for every scenario")
            for key in ("annualized_return", "annualized_volatility"):
                if not isfinite(stats[key]):
                    raise DataError(f"Invalid {key} in {path}")

            curves[path.name] = curve
            metrics[path.name] = stats
            weights[path.name] = allocation
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise DataError(f"Invalid backtest exports in {directory}: {error}") from error

    return pd.DataFrame(curves), pd.DataFrame(metrics).T, weights


def drawdowns(curves):
    return curves / curves.cummax() - 1


def date_axis(ax):
    locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.set_xlabel("Date UTC")


def save(fig, path):
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def period(frame):
    return f"{frame.index[0]:%d/%m/%Y} – {frame.index[-1]:%d/%m/%Y} (UTC)"


def plot_series(frame, title, ylabel, path, percentage=False):
    fig, ax = plt.subplots(figsize=(11, 5.2), layout="constrained")
    fig.suptitle(title, x=0.07, ha="left", fontsize=17, fontweight="bold")
    ax.set_title(period(frame), loc="left", color="#64748B", fontsize=10)
    for i, name in enumerate(frame):
        market = name == "market"
        dashed = name.endswith("_equal")
        ax.plot(frame.index, frame[name], label=label(name), color=COLORS[i % len(COLORS)],
                linewidth=2.2 if market else 1.65, linestyle="--" if dashed else "-")
    ax.axhline(0 if percentage else 100, color="#94A3B8", linewidth=1, linestyle=":")
    ax.set_ylabel(ylabel)
    if percentage:
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    date_axis(ax)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=min(3, len(frame.columns)))
    save(fig, path)


def plot_risk_return(metrics, dates, path):
    fig, ax = plt.subplots(figsize=(10.5, 5.5), layout="constrained")
    fig.suptitle("Rendement et risque annualisés", x=0.07, ha="left", fontsize=17, fontweight="bold")
    ax.set_title(period(dates), loc="left", color="#64748B", fontsize=10)
    for i, (name, row) in enumerate(metrics.iterrows()):
        ax.scatter(row["annualized_volatility"], row["annualized_return"],
                   label=label(name), color=COLORS[i % len(COLORS)],
                   marker="D" if name == "market" else ("s" if name.endswith("_equal") else "o"),
                   s=105, edgecolor="white", linewidth=0.8, zorder=3)
    ax.set_xlabel("Volatilité annualisée")
    ax.set_ylabel("Rendement annualisé")
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5))
    ax.margins(0.13)
    save(fig, path)


def plot_weights(weights, path):
    coins = sorted({coin for frame in weights.values() for coin in frame.columns})
    palette = COIN_COLORS if len(coins) <= len(COIN_COLORS) else plt.get_cmap("tab20", len(coins)).colors
    colors = dict(zip(coins, palette))
    columns = min(2, len(weights))
    rows = ceil(len(weights) / columns)
    height = 3.1 * rows + 1.3 + 0.25 * (ceil(len(coins) / 6) - 1)
    fig, axes = plt.subplots(rows, columns, figsize=(12, height),
                             squeeze=False, sharex=True, sharey=True)
    fig.suptitle("Évolution des poids effectifs", x=0.07, y=0.98, ha="left",
                 va="top", fontsize=17, fontweight="bold")
    first = next(iter(weights.values()))
    fig.text(0.07, 0.98 - 25 / (72 * height), period(first), va="top",
             color="#64748B", fontsize=10)
    for ax, (name, frame) in zip(axes.flat, weights.items()):
        complete = frame.reindex(columns=coins, fill_value=0)
        ax.stackplot(frame.index, complete.T.to_numpy(), colors=[colors[c] for c in coins],
                     baseline="zero", step="post", linewidth=0, labels=[TICKERS.get(c, c) for c in coins])
        ax.set_title(label(name), loc="left", fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.set_xlim(frame.index[0], frame.index[-1])
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        date_axis(ax)
        ax.set_xlabel("")
        ax.tick_params(labelbottom=True, labelleft=True)
    for ax in list(axes.flat)[len(weights):]:
        ax.set_visible(False)

    handles, names = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", ncol=min(6, len(coins)),
               bbox_to_anchor=(0.5, 0.015))
    bottom = max(0.07, (0.25 * ceil(len(coins) / 6) + 0.2) / height)
    fig.tight_layout(rect=(0.02, bottom, 0.99, 0.98 - 46 / (72 * height)), h_pad=2)
    save(fig, path)


def make_plots(directory: Path) -> Path:
    curves, metrics, weights = load_results(directory)
    output = Path(directory) / "figures"
    output.mkdir(exist_ok=True)
    with plt.rc_context({
        "font.family": "DejaVu Sans", "font.size": 10,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#CBD5E1", "axes.labelcolor": "#334155",
        "xtick.color": "#475569", "ytick.color": "#475569",
        "axes.grid": True, "grid.color": "#E2E8F0", "grid.linewidth": 0.7,
        "axes.axisbelow": True, "legend.frameon": False,
    }):
        plot_series(curves, "Performance des stratégies", "Base 100", output / "performance.png")
        plot_series(drawdowns(curves), "Drawdowns depuis les plus hauts", "Drawdown",
                    output / "drawdowns.png", percentage=True)
        plot_risk_return(metrics, curves, output / "risk_return.png")
        plot_weights(weights, output / "weights.png")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("outputs/quant_demo"),
                        help="Folder containing one or several exported backtests")
    args = parser.parse_args()
    output = make_plots(args.directory)
    print(f"Four figures saved in {output}")


if __name__ == "__main__":
    main()
