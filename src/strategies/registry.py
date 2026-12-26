"""Match rule names from the configuration to registered classes."""

from ..exceptions import ConfigError

SIGNALS = {}
WEIGHTINGS = {}
CONSTRAINTS = {}


def register(registry: dict, name: str):
    """Connect a configuration name to a class, as in the S4 EOD exercise."""
    def decorator(cls):
        if name in registry:
            raise ConfigError(f"Duplicate rule: {name}")
        registry[name] = cls
        return cls
    return decorator


def build_rule(registry: dict, spec: dict):
    params = spec.copy()
    name = params.pop("name")
    if name not in registry:
        raise ConfigError(f"Unknown rule {name!r}. Choose from {list(registry)}")
    return registry[name](**params)
