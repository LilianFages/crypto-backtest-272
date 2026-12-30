"""Registries: they link a name in the configuration to a class."""

from collections.abc import Callable

from crypto_backtest.exceptions import ConfigError

SIGNALS = {}
WEIGHTINGS = {}
CONSTRAINTS = {}


def register(registry: dict[str, type], name: str) -> Callable:
    """Class decorator: add the class to a registry under the given name."""
    def decorator(cls):
        registry[name] = cls
        return cls
    return decorator


def create_rule(registry: dict[str, type], config: dict) -> object:
    """Create a rule from its configuration, for example {"name": "momentum", "days": 30}."""
    params = dict(config)
    name = params.pop("name")
    if name not in registry:
        raise ConfigError(f"Unknown rule {name!r}. Choose from {list(registry)}")
    return registry[name](**params)
