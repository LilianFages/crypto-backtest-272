"""French texts of the application, and number formats."""

from datetime import date

from crypto_backtest.data import Dataset

# Name and explanation of each rule. A new rule without a text is shown with its own name.
SIGNALS = {
    "market_cap": ("Indice de marché", "Achète les plus grosses cryptos."),
    "momentum": ("Momentum", "Achète celles qui ont le plus monté."),
    "low_vol": ("Faible volatilité", "Achète celles dont le prix bouge le moins."),
}
WEIGHTINGS = {
    "equal": "Parts égales",
    "market_cap": "Selon la capitalisation",
    "inverse_vol": "Plus sur les moins volatiles",
}
FREQUENCIES = {"daily": "Jour", "weekly": "Semaine", "monthly": "Mois"}
METRICS = {
    "total_return": "Rendement total",
    "annualized_return": "Rendement annuel",
    "annualized_volatility": "Volatilité annuelle",
    "sharpe": "Ratio de Sharpe",
    "max_drawdown": "Perte maximale",
    "total_cost": "Frais payés",
}
NOT_PERCENTAGES = ["sharpe", "total_cost"]


def signal_name(signal: str) -> str:
    """Return the French name of a signal."""
    return SIGNALS.get(signal, (signal, ""))[0]


def format_metric(metric: str, value: float) -> str:
    """Write a metric with the French format, for example -12,5 %."""
    text = f"{value:.2f}" if metric in NOT_PERCENTAGES else f"{100 * value:.1f} %"
    return text.replace(".", ",")


def format_date(text: str) -> str:
    """Write a date with the French format, for example 31/12/2026."""
    return f"{date.fromisoformat(text):%d/%m/%Y}"


def dataset_name(dataset: Dataset) -> str:
    """Return the name of a data set, with its last day to tell two versions apart."""
    return f"{dataset.name} ({format_date(dataset.end)[:5]})"


def universe_name(universe: dict) -> str:
    """Return a short name for a universe."""
    if "coins" in universe:
        return f"liste de {len(universe['coins'])}"
    return universe.get("theme", "Binance")


def describe(config: dict) -> str:
    """Return a short name for a backtest, for example Momentum · Binance · top 10 · ..."""
    strategy = config["strategy"]
    weighting = strategy["weighting"]["name"]
    return " · ".join([
        signal_name(strategy["signal"]["name"]),
        universe_name(config["universe"]),
        f"top {strategy['top_n']}",
        WEIGHTINGS.get(weighting, weighting),
        FREQUENCIES[config["frequency"]],
        f"frais {config['transaction_cost_bps']} pb",
    ])
