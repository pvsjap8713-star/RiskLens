"""Shared building blocks for the HTML reports of every stage."""

from html import escape

import pandas as pd
import plotly.graph_objects as go

STYLE = """
body { font-family: "Segoe UI", Arial, sans-serif; color: #191919; background: #f5f6f8; margin: 0; }
main { max-width: 1080px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { margin: 0 0 4px; } h2 { font-size: 18px; margin: 0 0 4px; } p { color: #666; margin: 0 0 12px; }
section, .tile { background: #fff; border: 1px solid #e6e6e6; border-radius: 8px; padding: 16px; }
section { margin-top: 16px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 16px; }
.tile span { display: block; color: #666; font-size: 13px; } .tile b { font-size: 22px; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { padding: 7px 8px; text-align: right; border-bottom: 1px solid #e6e6e6; white-space: nowrap; }
thead th { white-space: normal; vertical-align: bottom; }
th:first-child, td:first-child { text-align: left; }
li { margin: 4px 0; line-height: 1.45; }
"""


def html_table(table: pd.DataFrame) -> str:
    return f'<div class="scroll">{table.to_html(index=False, border=0, escape=True)}</div>'


def html_list(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in items) + "</ul>"


def html_tiles(tiles: list[tuple[str, str]]) -> str:
    """The row of headline numbers at the top of a report."""
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><span>{escape(label)}</span><b>{escape(value)}</b></div>' for label, value in tiles
    ) + "</div>"


def html_figures(figures: list[tuple[str, str, go.Figure]]) -> str:
    """One section per (title, note, figure). Plotly itself is included once."""
    html = ""
    for number, (title, note, figure) in enumerate(figures):
        chart = figure.to_html(
            full_html=False, include_plotlyjs=(number == 0),
            config={"displaylogo": False, "responsive": True},
        )
        html += f"<section><h2>{escape(title)}</h2><p>{escape(note)}</p>{chart}</section>"
    return html


def html_page(title: str, body: str) -> str:
    """One self-contained page. It works without an internet connection."""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{STYLE}</style></head><body><main>
<h1>{escape(title)}</h1>
{body}
</main></body></html>"""
