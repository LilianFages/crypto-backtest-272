"""Page 1: download data and manage the data already downloaded."""

import subprocess
import sys
from pathlib import Path

import streamlit as st

from crypto_backtest.app import labels
from crypto_backtest.data import DataLibrary, Dataset
from crypto_backtest.data.coingecko import DELAY_WITH_KEY, DELAY_WITHOUT_KEY, CoinGecko, read_api_key
from crypto_backtest.exceptions import BacktestError

POPULAR_COINS = ["bitcoin", "ethereum", "solana", "ripple", "binancecoin", "dogecoin", "cardano",
                 "tron", "chainlink", "litecoin"]
KINDS = ["Une liste de cryptos", "Un thème", "Tout Binance"]
SECONDS_FOR_BINANCE = 0.5  # Approximate time to download the prices of one coin.


def show_api_key_status() -> None:
    """Tell the user whether the downloads will be fast."""
    if read_api_key():
        st.success("Clé API CoinGecko détectée : téléchargement rapide.", icon=":material/check_circle:")
        return
    st.error("Aucune clé API CoinGecko : tout fonctionne, mais le téléchargement est plus long.",
             icon=":material/key_off:")
    with st.expander("Comment ajouter une clé ?"):
        st.markdown(
            "1. Créer une clé gratuite sur [coingecko.com/en/api](https://www.coingecko.com/en/api) "
            "(offre **Demo**).\n"
            "2. L'enregistrer, seule, dans un fichier texte, par exemple `coingecko.txt`.\n"
            "3. Retourner dans le terminal qui a lancé l'application et l'arrêter avec `Ctrl + C`.\n"
            "4. Écrire ces deux lignes, avec le bon chemin :"
        )
        mac_tab, windows_tab = st.tabs(["macOS et Linux", "Windows (PowerShell)"])
        mac_tab.code('export COINGECKO_API_KEY="$(cat /chemin/vers/coingecko.txt)"\ncrypto-backtest', "bash")
        windows_tab.code('$env:COINGECKO_API_KEY = Get-Content "C:\\chemin\\vers\\coingecko.txt"\n'
                         "crypto-backtest", "powershell")


@st.cache_data(show_spinner="Lecture des thèmes sur CoinGecko")
def load_themes() -> list[str]:
    """Return the themes of CoinGecko. The list is only requested once."""
    return sorted(CoinGecko().themes())


def choose_universe() -> tuple[str, dict, int]:
    """Return the name, the configuration and the approximate size of the chosen universe."""
    kind = st.segmented_control("Que télécharger ?", KINDS, default=KINDS[0], required=True)
    if kind == KINDS[0]:
        coins = st.multiselect("Cryptos", POPULAR_COINS, POPULAR_COINS, accept_new_options=True,
                               help="Pour en ajouter une, écrire son identifiant CoinGecko : "
                                    "bitcoin, et non BTC.")
        name = ", ".join(coins[:2]) + (f" + {len(coins) - 2}" if len(coins) > 2 else "")
        return name, {"coins": coins}, len(coins)
    if kind == KINDS[1]:
        themes = load_themes()
        theme = st.selectbox("Thème", themes, index=themes.index("layer-1") if "layer-1" in themes else 0)
        return f"Thème {theme}", {"theme": theme}, 80
    st.caption("Stablecoins, copies d'une autre crypto et actions tokenisées sont exclus.")
    return "Binance", {"exchange": "binance"}, 500


def estimate_minutes(universe: dict, size: int) -> int:
    """Return the approximate duration of a download."""
    delay = DELAY_WITH_KEY if read_api_key() else DELAY_WITHOUT_KEY
    list_requests = 3 if "coins" in universe else 20  # Pages that link the coins to Binance.
    return max(1, round((list_requests * delay + size * (delay + SECONDS_FOR_BINANCE)) / 60))


def download(name: str, universe: dict) -> None:
    """Download a data set and show the progress."""
    progress = st.progress(0.0, "Recherche des cryptos sur Binance")

    def update(done: int, total: int) -> None:
        progress.progress(done / total, f"{done} cryptos sur {total}")

    try:
        DataLibrary().download(name, universe, update)
    except BacktestError as error:
        progress.empty()
        st.error(f"Le téléchargement a échoué. {error}")
        return
    st.session_state["downloaded"] = name
    st.rerun()  # Refresh the list of data sets.


def show_download() -> None:
    """Let the user choose and download new data."""
    with st.container(border=True):
        st.subheader("Télécharger")
        try:
            name, universe, size = choose_universe()
        except BacktestError as error:  # The list of themes comes from CoinGecko.
            st.error(f"CoinGecko ne répond pas, réessayer dans quelques minutes. {error}")
            return
        duration = estimate_minutes(universe, size)
        about = "" if "coins" in universe else "environ "
        st.caption(f"{about}{size} cryptos · 12 derniers mois · durée estimée : {duration} min · "
                   "garder cette page ouverte pendant le téléchargement".capitalize())
        if st.button("Télécharger", type="primary", icon=":material/download:", disabled=size == 0):
            download(name, universe)


def open_folder(folder: Path) -> None:
    """Open a folder in Finder, or in the equivalent of the system."""
    command = {"darwin": "open", "win32": "explorer"}.get(sys.platform, "xdg-open")
    subprocess.run([command, folder], check=False)


@st.dialog("Supprimer ces données ?")
def confirm_deletion(library: DataLibrary, dataset: Dataset) -> None:
    """Ask for a confirmation in a small window, then delete the files."""
    st.write(f"**{dataset.name}** sera supprimé définitivement de cet ordinateur.")
    if st.button("Supprimer définitivement", type="primary"):
        library.delete(dataset)
        st.rerun()


def show_dataset(library: DataLibrary, dataset: Dataset) -> None:
    """Show one data set and its buttons."""
    with st.container(border=True):
        description, update_column, delete_column = st.columns([6, 1.3, 1.3],
                                                               vertical_alignment="center")
        description.markdown(f"**{dataset.name}**")
        start, end, downloaded = (labels.format_date(text) for text in
                                  [dataset.start, dataset.end, dataset.downloaded_date])
        description.caption(f"{len(library.coins(dataset))} cryptos · du {start} au {end} · "
                            f"téléchargé le {downloaded}")
        if update_column.button("Actualiser", key=f"update_{dataset.folder}", width="stretch",
                                help="Télécharge une version récente. L'ancienne est conservée."):
            download(dataset.name, dataset.universe)
        if delete_column.button("Supprimer", key=f"delete_{dataset.folder}", width="stretch"):
            confirm_deletion(library, dataset)


def show() -> None:
    """Show the page."""
    st.title("Données")
    show_api_key_status()
    if "downloaded" in st.session_state:
        st.success(f"Données téléchargées : {st.session_state.pop('downloaded')}. "
                   "Le backtest peut être lancé depuis la page 2.", icon=":material/check_circle:")
    show_download()

    library = DataLibrary()
    datasets = library.datasets()
    st.subheader("Mes données")
    if not datasets:
        st.caption("Aucune donnée pour le moment. Un premier téléchargement est nécessaire avant de "
                   "lancer un backtest.")
        return
    path_column, button_column = st.columns([6, 1.3], vertical_alignment="center")
    path_column.caption(f"Enregistrées dans {library.directory}")
    if button_column.button("Ouvrir le dossier", width="stretch"):
        open_folder(library.directory)
    for dataset in datasets:
        show_dataset(library, dataset)
