"""Run from the repository root with python -m crypto_backtest."""

from .backtest import run_backtest


def main():
    config = {
        "start": "2026-03-01",
        "end": "2026-03-15",
        "source": "csv",
        "directory": "examples/data",
        "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        "strategy": {
            "top_n": 3,
            "signal": {"name": "market_cap"},
            "weighting": {"name": "market_cap"},
            "constraints": [{"name": "max_weight", "limit": 0.50}],
        },
        "frequency": "weekly",
        "min_history": 3,
        "initial_value": 100,
        "risk_free_rate": 0,
    }
    result = run_backtest(config)
    print("Synthetic CSV example. These are not market results.")
    print(result)
    result.to_csv("outputs/demo")


if __name__ == "__main__":
    main()
