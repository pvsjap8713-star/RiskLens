"""Interactive Plotly charts. Each function returns one figure."""

import pandas as pd
import plotly.graph_objects as go

from risklens.analytics import drawdowns, max_drawdown

INK, MUTED, GRID, WHITE = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE = "#257de0", "#f47230"
# Colour-blind-checked order. Portfolio is always blue; assets follow in config order.
LINE_COLOURS = [BLUE, ORANGE, "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]


def style(figure: go.Figure, height: int = 430) -> go.Figure:
    """One shared look for every chart."""
    figure.update_layout(
        height=height,
        margin=dict(l=10, r=20, t=40, b=10),
        paper_bgcolor=WHITE,
        plot_bgcolor=WHITE,
        font=dict(family="Segoe UI, Arial, sans-serif", size=13, color=INK),
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", title=None),
        hoverlabel=dict(bgcolor=WHITE, font_color=INK),
    )
    figure.update_xaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True,
                        ticks="outside", tickcolor=WHITE)
    figure.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True,
                        ticks="outside", tickcolor=WHITE)
    return figure


def growth_chart(wealth: pd.DataFrame) -> go.Figure:
    """Value of 100 invested on the first day."""
    if len(wealth.columns) > len(LINE_COLOURS):
        raise ValueError(f"The growth chart shows at most {len(LINE_COLOURS) - 1} assets.")
    figure = go.Figure()
    for name, colour in zip(wealth.columns, LINE_COLOURS):
        width = 3 if name == "Portfolio" else 1.5
        figure.add_scatter(
            x=wealth.index, y=wealth[name], name=name, mode="lines",
            line=dict(color=colour, width=width), hovertemplate="%{y:.1f}",
        )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(hoverformat="%d %b %Y")
    figure.update_yaxes(title="Value of 100 invested", rangemode="tozero")
    return style(figure, height=480)


def drawdown_chart(portfolio_wealth: pd.Series) -> go.Figure:
    """How far the portfolio was below its previous peak."""
    falls = drawdowns(portfolio_wealth)
    worst = max_drawdown(portfolio_wealth)
    figure = go.Figure()
    figure.add_scatter(
        x=falls.index, y=falls, mode="lines", fill="tozeroy", name="Drawdown",
        line=dict(color=BLUE, width=1.5), fillcolor="rgba(37,125,224,0.15)",
        hovertemplate="%{x|%d %b %Y}<br>%{y:.1%} from peak<extra></extra>",
    )
    if worst.trough is not None:
        figure.add_annotation(
            x=worst.trough, y=worst.size, text=f"{worst.size:.1%} on {worst.trough:%d %b %Y}",
            showarrow=True, arrowcolor=MUTED, ax=95, ay=0, font_color=INK,
        )
    figure.update_yaxes(title="Fall from previous peak", tickformat=".0%")
    return style(figure, height=360).update_layout(showlegend=False)


def correlation_chart(correlation: pd.DataFrame) -> go.Figure:
    """Heatmap from -1 (orange) through 0 (grey) to +1 (blue)."""
    values = correlation.round(2) + 0.0  # + 0.0 turns -0.00 into 0.00
    figure = go.Figure(
        go.Heatmap(
            z=values, x=values.columns, y=values.index, zmin=-1, zmax=1, xgap=2, ygap=2,
            colorscale=[[0, ORANGE], [0.5, "#f0f0f0"], [1, BLUE]],
            texttemplate="%{z:.2f}", textfont=dict(size=14),  # Plotly picks black or white
            hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>",
            colorbar=dict(title="Correlation", thickness=12, tickvals=[-1, -0.5, 0, 0.5, 1]),
        )
    )
    figure.update_yaxes(autorange="reversed")
    return style(figure)


def risk_chart(risk: pd.DataFrame) -> go.Figure:
    """Compare the money in each asset with the risk it brings."""
    ordered = risk.sort_values("share_of_risk")  # Plotly draws the last row at the top
    figure = go.Figure()
    for column, label, colour in [
        ("weight", "Share of money", ORANGE), ("share_of_risk", "Share of risk", BLUE)
    ]:
        figure.add_bar(
            y=ordered.index, x=ordered[column], name=label, orientation="h", marker_color=colour,
            text=[f"{v:.1%}" for v in ordered[column]], textposition="outside", cliponaxis=False,
            textfont_color=INK, hovertemplate="%{y}<br>" + label + ": %{x:.1%}<extra></extra>",
        )
    figure.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08)
    lowest, highest = ordered[["weight", "share_of_risk"]].min().min(), ordered[["weight", "share_of_risk"]].max().max()
    figure.update_xaxes(tickformat=".0%", range=[min(0, lowest * 1.35), highest * 1.30])  # room for outside labels
    return style(figure).update_layout(legend_traceorder="reversed", margin=dict(l=10, r=42, t=40, b=10))
