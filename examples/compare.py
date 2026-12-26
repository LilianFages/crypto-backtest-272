"""Run four configurations on the same synthetic daily data, from the project root."""

from crypto_backtest import run_backtest


def main():
    coins = {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]}
    theme = {"theme": "demo_defi"}
    common = {
        "start": "2026-03-01",
        "end": "2026-03-15",
        "frequency": "weekly",
        "min_history": 3,
        "source": "csv",
        "directory": "examples/data",
    }
    scenarios = {
        "market": {
            "universe": coins,
            "strategy": {
                "signal": {"name": "market_cap"},
                "top_n": 3,
                "weighting": {"name": "market_cap"},
                "constraints": [{"name": "max_weight", "limit": 0.50}],
            },
        },
        "thematic": {
            "universe": theme,
            "strategy": {
                "signal": {"name": "market_cap"},
                "top_n": 3,
                "weighting": {"name": "equal"},
            },
        },
        "quant": {
            "universe": coins,
            "strategy": {
                "signal": {"name": "momentum", "days": 3},
                "top_n": 2,
                "weighting": {"name": "inverse_vol", "days": 3},
            },
        },
        "combined": {
            "universe": theme,
            "strategy": {
                "signal": {"name": "low_vol", "days": 3},
                "top_n": 2,
                "weighting": {"name": "equal"},
                "constraints": [{"name": "max_weight", "limit": 0.60}],
            },
        },
    }

    print("Synthetic CSV examples. These are not market results.")
    for name, scenario in scenarios.items():
        result = run_backtest({**common, **scenario})
        print(f"\n{name.upper()}")
        print(result)
        result.to_csv(f"outputs/{name}")


if __name__ == "__main__":
    main()
