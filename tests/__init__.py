"""Unit tests. They use small fictional data, stored in tests/data."""

from pathlib import Path

DATA = Path(__file__).parent / "data"


def make_config(**changes) -> dict:
    """Return a configuration on the fictional data, with some changes."""
    config = {
        "start": "2026-03-01",
        "end": "2026-03-15",
        "source": "csv",
        "directory": DATA,
        "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
        "frequency": "weekly",
        "min_history": 3,
        "strategy": {
            "signal": {"name": "market_cap"},
            "top_n": 3,
            "weighting": {"name": "market_cap"},
            "constraints": [{"name": "max_weight", "limit": 0.5}],
        },
    }
    return {**config, **changes}
