"""Command line: crypto-backtest configs/momentum.json"""

import argparse
import json
import logging
import sys
import warnings
from pathlib import Path

from crypto_backtest.backtest import run_backtest
from crypto_backtest.exceptions import BacktestError

DEMO = Path(__file__).parent / "demo"


def show_messages() -> None:
    """Show the download progress and the warnings in the terminal."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    warnings.formatwarning = lambda message, *_: f"Warning: {message}\n"


def load_config(path: Path | None) -> dict:
    """Read a JSON configuration. Without a path, return the demonstration."""
    if path is not None:
        return json.loads(path.read_text(encoding="utf-8"))
    config = json.loads((DEMO / "scenario.json").read_text(encoding="utf-8"))
    config["directory"] = DEMO
    return config


def main() -> None:
    """Run the backtest given in the command line."""
    parser = argparse.ArgumentParser(description="Backtest of a crypto strategy")
    parser.add_argument("config", type=Path, nargs="?", help="JSON file (default: demonstration)")
    parser.add_argument("--output", type=Path, help="folder where the results are saved")
    args = parser.parse_args()
    show_messages()

    try:
        result = run_backtest(load_config(args.config))
    except (BacktestError, OSError, json.JSONDecodeError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
    print(result)
    if args.output:
        result.to_csv(args.output)
        print(f"Results saved in {args.output}")


if __name__ == "__main__":
    main()
