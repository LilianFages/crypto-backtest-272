"""Check whether the results depend on two parameters: the window and the frequency."""

from pathlib import Path

import pandas as pd

from crypto_backtest.cli import show_messages
from examples.common import market_config
from examples.quant import build_strategies, compare, summarize

OUTPUT = Path("outputs/sensitivity_2026")


def run_grid(config: dict, windows: list[int], frequencies: list[str], **settings: float) -> pd.DataFrame:
    """Return the metrics of each strategy for each window and each frequency."""
    tables = []
    for frequency in frequencies:
        for days in windows:
            results = compare({**config, "frequency": frequency}, build_strategies(days=days, **settings))
            table = summarize(results)
            table["excess_return"] = table["total_return"] - table.loc["market", "total_return"]
            table.insert(0, "frequency", frequency)
            table.insert(1, "days", days)
            tables.append(table)
    return pd.concat(tables).rename_axis("strategy").reset_index()


def main() -> None:
    """Run the study, then print and save the table."""
    show_messages()
    table = run_grid(market_config(), windows=[7, 14, 30], frequencies=["weekly", "monthly"],
                     top_n=10, pool=50, max_weight=0.30)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT / "summary.csv", index=False)
    columns = ["frequency", "days", "strategy", "total_return", "excess_return", "sharpe", "total_cost"]
    print(table[columns].round(3).to_string(index=False))
    print(f"Results saved in {OUTPUT}")


if __name__ == "__main__":
    main()
