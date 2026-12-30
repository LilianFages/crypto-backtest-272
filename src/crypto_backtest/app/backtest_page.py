"""Page 2: choose a strategy, run the backtest and read the results."""

import warnings
from datetime import date

import pandas as pd
import streamlit as st

from crypto_backtest import BacktestResult, run_backtest
from crypto_backtest.app import charts, labels
from crypto_backtest.data import DataLibrary, Dataset
from crypto_backtest.exceptions import BacktestError, BiasWarning
from crypto_backtest.strategies import SIGNALS, WEIGHTINGS

LARGE_UNIVERSE = 50  # Above this number of coins, the choice is limited to the largest ones.


def choose_dataset(datasets: list[Dataset]) -> Dataset:
    """Choose the data used by the backtest."""
    by_folder = {dataset.folder: dataset for dataset in datasets}
    if st.session_state.get("setting_dataset") not in by_folder:
        st.session_state.pop("setting_dataset", None)  # The data set has been deleted.
    folder = st.selectbox("Données", list(by_folder), key="setting_dataset",
                          format_func=lambda name: labels.dataset_name(by_folder[name]))
    return by_folder[folder]


def choose_strategy(coin_count: int, key: str) -> dict:
    """Choose the rules of the strategy and return their configuration."""
    signal = st.radio("Stratégie", list(SIGNALS), key="setting_signal", format_func=labels.signal_name,
                      captions=[labels.SIGNALS.get(name, ("", ""))[1] for name in SIGNALS])
    largest_top_n = max(2, min(30, coin_count))
    top_n = st.slider("Nombre de cryptos détenues", 1, largest_top_n, min(10, coin_count // 2 + 1),
                      key=f"setting_top_n_{key}")
    weightings = list(WEIGHTINGS)
    default = weightings.index("market_cap") if signal == "market_cap" else 0  # A market index uses caps.
    weighting = st.selectbox("Répartition du portefeuille", weightings, default,
                             key=f"setting_weighting_{signal}",
                             format_func=lambda name: labels.WEIGHTINGS.get(name, name))
    max_weight = st.slider("Poids maximal par crypto (%)", 5, 100, 100, 5, key="setting_max_weight")
    strategy = {"signal": {"name": signal}, "top_n": top_n, "weighting": {"name": weighting}}

    with st.expander("Réglages avancés de la stratégie"):
        days = st.slider("Jours observés", 2, 30, 30, key="setting_days",
                         help="Utilisé par le momentum et les règles de volatilité.")
        if coin_count > LARGE_UNIVERSE and st.checkbox(
                "Écarter les petites cryptos", True, key="setting_use_pool",
                help="Choisit uniquement parmi les plus grosses capitalisations du moment."):
            strategy["pool"] = st.number_input("Nombre de grosses cryptos conservées", top_n, coin_count,
                                               max(top_n, LARGE_UNIVERSE), key=f"setting_pool_{key}_{top_n}")
    for rule, registry in [(strategy["signal"], SIGNALS), (strategy["weighting"], WEIGHTINGS)]:
        if registry[rule["name"]].days > 0:
            rule["days"] = days
    if max_weight < 100:
        strategy["constraints"] = [{"name": "max_weight", "limit": max_weight / 100}]
    return strategy


def choose_config(library: DataLibrary, dataset: Dataset) -> dict:
    """Choose all the settings and return the configuration of the backtest."""
    key = dataset.folder  # The limits of these settings depend on the data set.
    first_day, last_day = date.fromisoformat(dataset.start), date.fromisoformat(dataset.end)
    start, end = st.slider("Période", first_day, last_day, (first_day, last_day), format="DD/MM/YY",
                           key=f"setting_period_{key}")
    coins = library.coins(dataset)
    selection = st.multiselect("Cryptos", coins, placeholder=f"Toutes ({len(coins)})",
                               key=f"setting_coins_{key}")
    strategy = choose_strategy(len(selection or coins), key)
    frequency = st.segmented_control("Rebalancer chaque", list(labels.FREQUENCIES), default="weekly",
                                     required=True, format_func=labels.FREQUENCIES.get,
                                     key="setting_frequency", width="stretch")
    cost = st.number_input("Frais (points de base)", 0, 1000, 20, 5, key="setting_cost",
                           help="20 = 0,10 % à la vente et 0,10 % à l'achat.")
    with st.expander("Réglages avancés du portefeuille"):
        initial_value = st.number_input("Valeur initiale", 1, value=100, key="setting_value")
        risk_free_rate = st.number_input("Taux sans risque annuel (%)", 0.0, 100.0, 0.0, key="setting_rate")
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "source": "csv",
        "directory": str(library.path(dataset)),
        "universe": {"coins": selection} if selection else dataset.universe,
        "strategy": strategy,
        "frequency": frequency,
        "transaction_cost_bps": cost,
        "initial_value": initial_value,
        "risk_free_rate": risk_free_rate / 100,
    }


def run(config: dict) -> None:
    """Run the backtest and keep it in memory."""
    try:
        with warnings.catch_warnings(), st.spinner("Calcul en cours"):
            warnings.simplefilter("ignore", BiasWarning)  # The page shows its own message.
            result = run_backtest(config)
    except BacktestError as error:
        st.error(f"Le backtest n'a pas pu être lancé. {error}")
        return
    runs = st.session_state["runs"]
    name = labels.describe(config)
    if name in runs and runs[name][0] != config:  # Same name, but other advanced settings.
        name = f"{name} ({len(runs) + 1})"
    runs[name] = (config, result)
    st.session_state["last_run"] = name


def group_small_weights(weights: pd.DataFrame, count: int = 10) -> pd.DataFrame:
    """Keep the largest coins and add up the others, so that the chart stays readable."""
    largest = weights.mean().nlargest(count).index
    grouped = weights[largest].copy()
    if len(largest) < weights.shape[1]:
        grouped["autres"] = weights.drop(columns=largest).sum(axis=1)
    return grouped


def show_result(name: str, config: dict, result: BacktestResult) -> None:
    """Show the metrics, the charts and the weights."""
    st.markdown(f"#### {name}")
    for column, (metric, title) in zip(st.columns(len(labels.METRICS)), labels.METRICS.items(), strict=True):
        column.metric(title, labels.format_metric(metric, result.metrics[metric]), border=True)

    charts.show_chart("Performance (base 100)", result.track_record.to_frame("Portefeuille"), "performance")
    charts.show_chart("Perte depuis le plus haut (%)", 100 * result.drawdown.to_frame("Perte"), "pertes",
                      area=True, height=220)
    charts.show_chart("Répartition du portefeuille (%)", 100 * group_small_weights(result.effective_weights),
                      "repartition", area=True, height=400, excel=result.effective_weights)
    weights = result.target_weights.sort_index(ascending=False)
    weights.index = weights.index.strftime("%d/%m/%Y")
    displayed = weights.style.format(lambda weight: f"{100 * weight:.1f} %" if weight > 0 else "")
    charts.show_table("Poids choisis à chaque rebalancement", weights, displayed, "poids")

    with st.expander("Configuration de ce backtest"):
        st.json(config)
    if "coins" not in config["universe"]:
        st.caption("Biais de survie : la liste des cryptos est celle du jour du téléchargement. Celles qui "
                   "ont disparu avant sont absentes, ce qui peut embellir les résultats.")


def show() -> None:
    """Show the page."""
    title_column, button_column = st.columns([5, 1.4], vertical_alignment="center")
    title_column.title("Backtest")
    library = DataLibrary()
    datasets = library.datasets()
    if not datasets:
        st.info("Il faut d'abord télécharger des données, depuis la page 1.", icon=":material/database:")
        return

    with st.sidebar:
        config = choose_config(library, choose_dataset(datasets))
    if button_column.button("Lancer le backtest", type="primary", icon=":material/play_arrow:",
                            width="stretch"):
        run(config)

    name = st.session_state.get("last_run")
    if name in st.session_state["runs"]:
        show_result(name, *st.session_state["runs"][name])
    else:
        st.info("Choisir les réglages à gauche, puis lancer le backtest.", icon=":material/tune:")
