"""Compare two versions of a thematic index: weighted by market cap, or equally weighted."""

import argparse
from pathlib import Path

from crypto_backtest.cli import show_messages
from examples.common import study_config
from examples.quant import compare, summarize

STRATEGIES = {
    "market_cap": {
        "signal": {"name": "market_cap"},
        "top_n": 10,
        "weighting": {"name": "market_cap"},
        "constraints": [{"name": "max_weight", "limit": 0.30}],
    },
    "equal": {
        "signal": {"name": "market_cap"},
        "top_n": 10,
        "weighting": {"name": "equal"},
    },
}


def main() -> None:
    """Run the study on the theme given in the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", default="layer-1", help="CoinGecko category (default: layer-1)")
    theme = parser.parse_args().theme
    show_messages()

    results = compare(study_config(f"data/themes_2026/{theme}", {"theme": theme}), STRATEGIES)
    output = Path("outputs/themes_2026") / theme
    for name, result in results.items():
        result.to_csv(output / name)
    print(summarize(results).round(3).to_string())
    print(f"Results saved in {output}")


if __name__ == "__main__":
    main()
