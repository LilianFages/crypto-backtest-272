"""Structure of the application: three pages and a menu."""

import streamlit as st

from crypto_backtest.app import backtest_page, comparison_page, data_page
from crypto_backtest.data import DataLibrary


def keep_settings() -> None:
    """Keep the settings when the user visits another page. Streamlit forgets them by default."""
    for key in st.session_state:
        if str(key).startswith("setting_"):
            st.session_state[key] = st.session_state[key]


def main() -> None:
    """Show the menu and the selected page."""
    st.set_page_config(page_title="Crypto Backtest", layout="wide")
    st.html("<style>.stMainBlockContainer {padding-top: 4.5rem}</style>")  # Less empty space.
    st.session_state.setdefault("runs", {})  # Backtests done since the application was opened.
    keep_settings()

    # Without any data, the application starts with the download page.
    if "first_page" not in st.session_state:
        st.session_state["first_page"] = "backtest" if DataLibrary().datasets() else "data"
    first_page = st.session_state["first_page"]
    pages = [
        st.Page(data_page.show, title="1. Données", icon=":material/database:", url_path="donnees",
                default=first_page == "data"),
        st.Page(backtest_page.show, title="2. Backtest", icon=":material/show_chart:", url_path="backtest",
                default=first_page == "backtest"),
        st.Page(comparison_page.show, title="3. Comparaison", icon=":material/compare_arrows:",
                url_path="comparaison"),
    ]
    st.navigation(pages, position="top").run()


if __name__ == "__main__":
    main()
