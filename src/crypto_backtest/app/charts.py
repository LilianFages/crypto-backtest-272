"""Charts and tables, with their export buttons."""

from io import BytesIO

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

COLORS = ["#17324d", "#d1603d", "#3a7d6b", "#e0a83e", "#6a5d8c", "#4c9bb5", "#8a5a44", "#b0506f",
          "#7b8fa6", "#9bb07a", "#c9ced6"]
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@st.cache_data(show_spinner=False)
def to_excel(table: pd.DataFrame) -> bytes:
    """Return the content of an Excel file."""
    file = BytesIO()
    table.to_excel(file)
    return file.getvalue()


def show_title(title: str, table: pd.DataFrame, file_name: str) -> None:
    """Show a title, with a button on the right to download the numbers."""
    left, right = st.columns([5, 1], vertical_alignment="center")
    left.markdown(f"**{title}**")
    right.download_button("Excel", to_excel(table), f"{file_name}.xlsx", EXCEL_TYPE, key=f"excel_{file_name}",
                          icon=":material/download:", type="tertiary", on_click="ignore", width="stretch")


def show_table(title: str, table: pd.DataFrame, displayed: pd.DataFrame, file_name: str) -> None:
    """Show a table. The Excel file contains the exact numbers, not the displayed texts."""
    with st.container(border=True):
        show_title(title, table, file_name)
        st.dataframe(displayed)


def show_chart(title: str, table: pd.DataFrame, file_name: str, area: bool = False,
               height: int = 340, excel: pd.DataFrame | None = None) -> None:
    """Draw one curve, or one coloured area, per column. The camera button saves a PNG image.

    The Excel file contains the numbers of the chart, or the table excel if it is given.
    """
    figure = go.Figure()
    for name, color in zip(table.columns, COLORS * 10, strict=False):
        style = {"stackgroup": "areas", "line": {"width": 0, "color": color, "shape": "hv"},
                 "fillcolor": color} if area else {"line": {"width": 2, "color": color}}
        figure.add_scatter(x=table.index, y=table[name], name=name, mode="lines",
                           hovertemplate="%{y:.1f}", **style)
    figure.update_layout(
        height=height, hovermode="x unified", showlegend=len(table.columns) > 1, separators=", ",
        margin={"l": 45, "r": 10, "t": 30, "b": 30}, legend={"orientation": "h", "y": -0.12},
        plot_bgcolor="white", font={"color": "#1c2430"}, hoverlabel={"bgcolor": "white"},
    )
    figure.update_xaxes(tickformat="%d/%m/%y", hoverformat="%d/%m/%Y", showgrid=False, linecolor="#c9ced6",
                        automargin=True)
    figure.update_yaxes(gridcolor="#eceef1", zeroline=False)
    config = {"displaylogo": False, "displayModeBar": True, "modeBarButtons": [["toImage"]],
              "toImageButtonOptions": {"format": "png", "filename": file_name, "scale": 3}}
    with st.container(border=True):
        show_title(title, table if excel is None else excel, file_name)
        st.plotly_chart(figure, theme=None, config=config, key=f"chart_{file_name}")
