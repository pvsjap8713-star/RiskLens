"""Interactive charts for backtesting and stress testing."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from risklens.charts import BLUE, INK, LINE_COLOURS, MUTED, ORANGE, style
from risklens.risk_charts import MODEL_COLOURS

RED = "#ec4647"


def exceptions_chart(aligned: pd.DataFrame, window: int, confidence: float) -> go.Figure:
    """Actual losses, the VaR forecast for the same day, and the exceptions. One panel per model."""
    part = aligned.query("window == @window and confidence == @confidence")
    counts = part.groupby("model")["exception"].sum()
    figure = make_subplots(
        rows=len(MODEL_COLOURS), cols=1, shared_xaxes=True, shared_yaxes="all", vertical_spacing=0.06,
        subplot_titles=[f"{model}: {counts[model]} exceptions" for model in MODEL_COLOURS],
    )
    for row, (model, colour) in enumerate(MODEL_COLOURS.items(), start=1):
        data = part[part["model"] == model]
        hits = data[data["exception"]]
        figure.add_scatter(
            x=data["date"], y=data["loss"], mode="lines", name="Actual loss (gains are negative)",
            line=dict(color="#b8b8b8", width=0.9), legendgroup="loss", showlegend=(row == 1),
            hovertemplate="%{y:.2%}", row=row, col=1,
        )
        figure.add_scatter(
            x=data["date"], y=data["var"], mode="lines", name=f"{model} VaR",
            line=dict(color=colour, width=1.8), hovertemplate="%{y:.2%}", row=row, col=1,
        )
        figure.add_scatter(
            x=hits["date"], y=hits["loss"], mode="markers", name="Exception",
            marker=dict(color=RED, size=7, line=dict(color="white", width=1)), legendgroup="hit",
            showlegend=(row == 1), hovertemplate="%{y:.2%} loss", row=row, col=1,
        )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(hoverformat="%d %b %Y")
    figure.update_yaxes(tickformat=".0%")
    style(figure, height=250 * len(MODEL_COLOURS) + 70)
    return figure.update_layout(legend_y=1.05, margin_t=80)


def rates_chart(results: pd.DataFrame, power: pd.DataFrame) -> go.Figure:
    """Exception rates against the promised rate and the range the Kupiec test does not reject."""
    levels = list(results["confidence"].unique())
    figure = make_subplots(rows=1, cols=len(levels), horizontal_spacing=0.1,
                           subplot_titles=[f"{level:.0%} VaR" for level in levels])
    for column, level in enumerate(levels, start=1):
        part = results[results["confidence"] == level]
        days = part["days"].iloc[0]
        band = power.query("confidence == @level and days == @days").iloc[0]
        for window, colour in zip(sorted(part["window"].unique()), [BLUE, ORANGE]):
            data = part[part["window"] == window]
            figure.add_bar(
                x=data["model"], y=data["rate"], name=f"{window}-day window", marker_color=colour,
                legendgroup=str(window), showlegend=(column == 1), text=[f"{v:.1%}" for v in data["rate"]],
                textposition="outside", textfont_color=INK, cliponaxis=False,
                hovertemplate="%{x}: %{y:.2%}<extra></extra>", row=1, col=column,
            )
        figure.add_hrect(
            y0=band["fewest_not_rejected"] / days, y1=band["most_not_rejected"] / days,
            fillcolor="#008a17", opacity=0.12, line_width=0, layer="below", row=1, col=column,
        )
        figure.add_hline(y=1 - level, line=dict(color=INK, width=1.5, dash="dash"), row=1, col=column)
        top = max(part["rate"].max(), band["most_not_rejected"] / days)
        figure.update_yaxes(range=[0, top * 1.18], tickformat=".1%", row=1, col=column)
    figure.update_layout(barmode="group", bargap=0.35, bargroupgap=0.06)
    style(figure, height=430)
    return figure.update_layout(legend_y=1.1, margin_t=80)


def contribution_chart(contributions: pd.DataFrame, totals: pd.Series) -> go.Figure:
    """Stacked contribution of each asset, with the portfolio total as a diamond."""
    ordered = contributions.iloc[::-1]  # Plotly draws the last row at the top
    totals = totals[ordered.index]
    figure = go.Figure()
    for asset, colour in zip(ordered.columns, LINE_COLOURS[1:]):
        figure.add_bar(
            y=ordered.index, x=ordered[asset], name=asset, orientation="h",
            marker=dict(color=colour, line=dict(color="white", width=1)),
            hovertemplate="%{y}<br>" + asset + ": %{x:.2%}<extra></extra>",
        )
    figure.add_scatter(
        y=ordered.index, x=totals, mode="markers", name="Portfolio total",
        marker=dict(symbol="diamond", size=11, color=INK, line=dict(color="white", width=1.5)),
        hovertemplate="%{y}<br>Portfolio: %{x:.2%}<extra></extra>",
    )
    left = min(ordered.clip(upper=0).sum(axis=1).min(), 0)
    right = max(ordered.clip(lower=0).sum(axis=1).max(), 0)
    room = max(right - left, 0.01) * 0.13
    right_room = room
    for name, total in totals.items():
        neg_end = ordered.loc[name].clip(upper=0).sum()
        pos_end = ordered.loc[name].clip(lower=0).sum()
        if neg_end == 0 and pos_end > 0:
            right_room = room * 1.1
            figure.add_annotation(x=pos_end, y=name, text=f"<b>{total:.1%}</b>", showarrow=False,
                                  xanchor="left", xshift=6)
        else:
            figure.add_annotation(x=neg_end, y=name, text=f"<b>{total:.1%}</b>", showarrow=False,
                                  xanchor="right", xshift=-6)
    figure.update_layout(barmode="relative", bargap=0.4)
    figure.update_xaxes(tickformat=".0%", range=[left - room, right + right_room],
                        title="Contribution to portfolio return")
    return style(figure, height=160 + 48 * len(ordered)).update_layout(margin_t=80)


def crisis_path_chart(returns: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> go.Figure:
    """Value of 100 at the last close before a crisis."""
    part = returns[(returns.index > start) & (returns.index <= end)]
    path = pd.concat([pd.DataFrame(100.0, index=[start], columns=part.columns), 100 * (1 + part).cumprod()])
    figure = go.Figure()
    for name, colour in zip(path.columns, LINE_COLOURS):
        figure.add_scatter(x=path.index, y=path[name], name=name, mode="lines", hovertemplate="%{y:.1f}",
                           line=dict(color=colour, width=3 if name == "Portfolio" else 1.7))
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(hoverformat="%d %b %Y")
    figure.update_yaxes(title="Value (start = 100)")
    return style(figure).update_layout(legend_y=1.06, margin_t=68)


def volatility_chart(portfolio_returns: pd.Series, volatile: pd.Series, threshold: float, days: int) -> go.Figure:
    """Volatility of the previous days, with the threshold that separates the two groups."""
    before = portfolio_returns.rolling(days).std().shift(1).dropna()
    figure = go.Figure()
    figure.add_scatter(x=before.index, y=before, mode="lines", name="Volatility of the previous days",
                       line=dict(color=BLUE, width=1.5), hovertemplate="%{x|%d %b %Y}: %{y:.2%}<extra></extra>")
    figure.add_scatter(x=before.index, y=before.where(volatile), mode="lines", name="Volatile days",
                       line=dict(color=RED, width=3), connectgaps=False,
                       hovertemplate="%{x|%d %b %Y}: %{y:.2%}<extra></extra>")
    figure.add_hline(y=threshold, line=dict(color=MUTED, width=1.5, dash="dash"),
                     annotation_text=f"Threshold {threshold:.2%}", annotation_position="top left")
    figure.update_yaxes(title="Daily volatility", tickformat=".1%", rangemode="tozero")
    return style(figure, height=360)
