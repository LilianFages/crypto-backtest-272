"""Page 3: compare the backtests run since the application was opened."""

import pandas as pd
import streamlit as st

from crypto_backtest.app import charts, labels


def show() -> None:
    """Show the page."""
    title_column, button_column = st.columns([5, 1.4], vertical_alignment="center")
    title_column.title("Comparaison")
    runs = st.session_state["runs"]
    if not runs:
        st.info("Les backtests lancés depuis la page 2 apparaîtront ici.", icon=":material/show_chart:")
        return
    if button_column.button("Tout effacer", icon=":material/delete:", width="stretch"):
        runs.clear()
        st.rerun()

    names = st.multiselect("Backtests comparés", list(runs), list(runs))
    if not names:
        return
    if len({(runs[name][0]["start"], runs[name][0]["end"]) for name in names}) > 1:
        st.warning("Ces backtests n'ont pas la même période : leurs rendements ne sont pas comparables.")
    results = {name: runs[name][1] for name in names}
    track_records = pd.DataFrame({name: result.track_record for name, result in results.items()})
    charts.show_chart("Performance (base 100)", track_records, "comparaison_performance", height=450)

    table = pd.DataFrame({name: result.metrics for name, result in results.items()}).T[list(labels.METRICS)]
    displayed = table.apply(lambda column: [labels.format_metric(column.name, value) for value in column])
    charts.show_table("Métriques", table.rename(columns=labels.METRICS),
                      displayed.rename(columns=labels.METRICS), "comparaison_metriques")
