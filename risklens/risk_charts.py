"""Interactive charts that compare the VaR and ES models."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.stats import norm

from risklens.charts import BLUE, INK, MUTED, ORANGE, style

AQUA, PURPLE = "#00b894", "#6a4ce2"
MODEL_COLOURS = {"Historical": BLUE, "Normal": ORANGE, "EWMA": AQUA, "FHS": PURPLE}


def rolling_chart(rolling: pd.DataFrame, measure: str, window: int) -> go.Figure:
    """One panel per confidence level; one line per model. measure is "var" or "es"."""
    levels = list(rolling["confidence"].unique())
    label = measure.upper().replace("VAR", "VaR")
    figure = make_subplots(
        rows=len(levels), cols=1, shared_xaxes=True, shared_yaxes="all", vertical_spacing=0.09,
        subplot_titles=[f"{level:.0%} {label}" for level in levels],
    )
    for row, level in enumerate(levels, start=1):
        for model, colour in MODEL_COLOURS.items():
            part = rolling.query("confidence == @level and model == @model and window == @window")
            figure.add_scatter(
                x=part["date"], y=part[measure], name=model, legendgroup=model, showlegend=(row == 1),
                mode="lines", line=dict(color=colour, width=1.7), hovertemplate="%{y:.2%}", row=row, col=1,
            )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(hoverformat="%d %b %Y")
    figure.update_yaxes(tickformat=".0%", rangemode="tozero")
    style(figure, height=300 * len(levels) + 60)
    return figure.update_layout(legend_y=1.06, margin_t=70)


def window_chart(rolling: pd.DataFrame, model: str, confidence: float) -> go.Figure:
    """The same model estimated from different window lengths, on common dates."""
    first_common = rolling.groupby("window")["date"].min().max()
    figure = go.Figure()
    for window, colour in zip(sorted(rolling["window"].unique()), [BLUE, ORANGE, AQUA]):
        part = rolling.query(
            "confidence == @confidence and model == @model and window == @window and date >= @first_common"
        )
        figure.add_scatter(
            x=part["date"], y=part["var"], name=f"{window} days", mode="lines",
            line=dict(color=colour, width=1.8), hovertemplate="%{y:.2%}",
        )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(hoverformat="%d %b %Y")
    figure.update_yaxes(title=f"{confidence:.0%} VaR", tickformat=".1%", rangemode="tozero")
    return style(figure, height=360)


def latest_chart(latest: pd.DataFrame, window: int) -> go.Figure:
    """VaR and ES for the next trading day, by model and confidence level."""
    levels = list(latest["confidence"].unique())
    figure = make_subplots(
        rows=1, cols=len(levels), shared_yaxes=True, shared_xaxes="all", horizontal_spacing=0.06,
        subplot_titles=[f"{level:.0%} confidence" for level in levels],
    )
    for column, level in enumerate(levels, start=1):
        part = latest.query("confidence == @level and window == @window")
        for measure, label, colour in [("var", "VaR", BLUE), ("es", "Expected Shortfall", ORANGE)]:
            figure.add_bar(
                x=part["model"], y=part[measure], name=label, legendgroup=label, showlegend=(column == 1),
                marker_color=colour, text=[f"{v:.2%}" for v in part[measure]], textposition="outside",
                textfont_color=INK, cliponaxis=False, row=1, col=column,
                hovertemplate="%{x} " + label + ": %{y:.2%}<extra></extra>",
            )
    top = latest.query("window == @window")["es"].max()
    figure.update_layout(barmode="group", bargap=0.35, bargroupgap=0.06)
    figure.update_yaxes(tickformat=".1%", range=[0, top * 1.15])
    style(figure, height=400)
    return figure.update_layout(legend_y=1.1, margin_t=80)


def distribution_chart(returns: pd.Series, latest: pd.DataFrame, window: int, confidence: float) -> go.Figure:
    """The window's actual returns, the fitted normal curve, and where VaR falls."""
    part = returns.iloc[-window:]
    bin_size = 0.0025
    figure = go.Figure()
    figure.add_histogram(
        x=part, xbins=dict(start=-0.2, end=0.2, size=bin_size), name="Actual days",
        marker=dict(color="#9dc8f7", line=dict(color="white", width=1)),
        hovertemplate="%{x}: %{y} days<extra></extra>",
    )
    edge = max(abs(part.min()), abs(part.max())) * 1.15
    grid = np.linspace(-edge, edge, 300)
    curve = norm.pdf(grid, part.mean(), part.std(ddof=1)) * window * bin_size
    figure.add_scatter(
        x=grid, y=curve, name="Normal distribution", mode="lines", line=dict(color=MUTED, width=2), hoverinfo="skip"
    )
    height = curve.max()
    for model in ["Historical", "Normal"]:
        var = latest.query("model == @model and window == @window and confidence == @confidence")["var"].iloc[0]
        figure.add_scatter(
            x=[-var, -var], y=[0, height], mode="lines", name=f"{model} VaR: {var:.2%} loss",
            line=dict(color=MODEL_COLOURS[model], width=2.5, dash="solid" if model == "Historical" else "dash"),
            hovertemplate=f"{model} {confidence:.0%} VaR: {var:.2%} loss<extra></extra>",
        )
    figure.update_xaxes(title="Daily portfolio return (losses on the left)", tickformat=".0%", range=[-edge, edge])
    figure.update_yaxes(title="Number of days")
    return style(figure, height=400)
