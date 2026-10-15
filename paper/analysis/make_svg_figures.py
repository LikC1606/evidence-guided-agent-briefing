#!/usr/bin/env python3
"""Create small, dependency-free SVG figures from the analysis outputs."""

from __future__ import annotations

import csv
import html
from pathlib import Path


OUT = Path(__file__).resolve().parent / "results" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def esc(value: object) -> str:
    return html.escape(str(value))


def header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937} .axis{stroke:#374151;stroke-width:1} .grid{stroke:#d1d5db;stroke-width:1} .small{font-size:12px} .label{font-size:14px} .title{font-size:18px;font-weight:600}</style>',
        f'<text x="24" y="28" class="title">{esc(title)}</text>',
    ]


def footer(lines: list[str]) -> None:
    lines.append("</svg>")


def benchmark_figure() -> None:
    rows = [
        ("content v1", 6, "#2563eb"),
        ("content v2", 8, "#2563eb"),
        ("structure v1", 0, "#6b7280"),
        ("structure v2", -1, "#dc2626"),
    ]
    width, height = 720, 420
    lines = header(width, height, "Frozen EGAB reanalysis: pass@budget contrasts")
    x0, y0, plot_w, plot_h = 90, 70, 570, 270
    for tick in range(-2, 10, 2):
        y = y0 + plot_h - (tick + 2) / 12 * plot_h
        lines.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+plot_w}" y2="{y:.1f}" class="grid"/>')
        lines.append(f'<text x="{x0-34}" y="{y+4:.1f}" class="small">{tick:+d}</text>')
    zero_y = y0 + plot_h - (0 + 2) / 12 * plot_h
    lines.append(f'<line x1="{x0}" y1="{zero_y:.1f}" x2="{x0+plot_w}" y2="{zero_y:.1f}" class="axis"/>')
    bar_w = 82
    for i, (label, value, color) in enumerate(rows):
        x = x0 + 45 + i * 130
        y_value = y0 + plot_h - (value + 2) / 12 * plot_h
        y = min(zero_y, y_value)
        h = abs(zero_y - y_value)
        if h < 2:
            h = 2
        lines.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_w}" height="{h:.1f}" fill="{color}"/>')
        lines.append(f'<text x="{x+bar_w/2}" y="{y-8:.1f}" text-anchor="middle" class="label">{value:+d}</text>')
        lines.append(f'<text x="{x+bar_w/2}" y="{y0+plot_h+28}" text-anchor="middle" class="small">{esc(label)}</text>')
    lines.append(f'<text x="{x0+plot_w/2}" y="390" text-anchor="middle" class="small">difference in solved tasks versus matched control</text>')
    footer(lines)
    (OUT / "figure_benchmark_contrasts.svg").write_text("\n".join(lines) + "\n", encoding="utf-8")


def simulation_figure() -> None:
    rows = list(csv.DictReader((OUT.parent / "mechanism_simulation.csv").open(encoding="utf-8")))
    rows = [r for r in rows if float(r["context_cost"]) == 0.15 and float(r["anchoring"]) == 0.5]
    fits = sorted({float(r["fit"]) for r in rows})
    feedbacks = sorted({float(r["feedback"]) for r in rows})
    lookup = {(float(r["fit"]), float(r["feedback"])): float(r["utility_delta"]) for r in rows}
    width, height = 720, 400
    lines = header(width, height, "Synthetic mechanism sensitivity: utility delta")
    x0, y0, cell_w, cell_h = 100, 70, 88, 48
    values = list(lookup.values())
    vmax = max(abs(v) for v in values) or 1.0
    for j, feedback in enumerate(feedbacks):
        lines.append(f'<text x="{x0+j*cell_w+cell_w/2}" y="55" text-anchor="middle" class="small">fb {feedback:.1f}</text>')
    for i, fit in enumerate(fits):
        lines.append(f'<text x="75" y="{y0+i*cell_h+30}" text-anchor="end" class="small">fit {fit:.2f}</text>')
        for j, feedback in enumerate(feedbacks):
            value = lookup[(fit, feedback)]
            intensity = min(1.0, abs(value) / vmax)
            color = f'rgb({int(220 - 120*max(value,0)/vmax):.0f},{int(220 - 120*max(-value,0)/vmax):.0f},{int(220 - 120*max(-value,0)/vmax):.0f})'
            if value >= 0:
                color = f'rgb({int(185-80*intensity)},{int(225-45*intensity)},{int(205-20*intensity)})'
            else:
                color = f'rgb({int(240-15*intensity)},{int(200-80*intensity)},{int(200-80*intensity)})'
            x, y = x0 + j*cell_w, y0 + i*cell_h
            lines.append(f'<rect x="{x}" y="{y}" width="{cell_w-4}" height="{cell_h-4}" fill="{color}" stroke="#ffffff"/>')
            lines.append(f'<text x="{x+(cell_w-4)/2}" y="{y+27}" text-anchor="middle" class="small">{value:+.3f}</text>')
    lines.append(f'<text x="{x0+2*cell_w}" y="350" text-anchor="middle" class="small">context cost = 0.15, anchoring = 0.50</text>')
    footer(lines)
    (OUT / "figure_simulation_heatmap.svg").write_text("\n".join(lines) + "\n", encoding="utf-8")


def literature_figure() -> None:
    rows = list(csv.DictReader((OUT.parent.parent / "literature_coding.csv").open(encoding="utf-8")))
    counts = {}
    for row in rows:
        counts[row["class"]] = counts.get(row["class"], 0) + 1
    order = [("direct_agent", "direct Agent"), ("adjacent_human", "adjacent human"), ("repository_motivating", "repository")]
    width, height = 720, 360
    lines = header(width, height, "Evidence coverage in the coded literature")
    x0, y0, plot_w, plot_h = 90, 70, 570, 210
    max_value = max(counts.values())
    for tick in range(0, max_value + 2, 2):
        y = y0 + plot_h - tick / (max_value + 1) * plot_h
        lines.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+plot_w}" y2="{y:.1f}" class="grid"/>')
        lines.append(f'<text x="{x0-20}" y="{y+4:.1f}" text-anchor="end" class="small">{tick}</text>')
    colors = ["#2563eb", "#d97706", "#6b7280"]
    for i, ((key, label), color) in enumerate(zip(order, colors)):
        value = counts[key]
        x = x0 + 70 + i * 165
        h = value / (max_value + 1) * plot_h
        y = y0 + plot_h - h
        lines.append(f'<rect x="{x}" y="{y:.1f}" width="100" height="{h:.1f}" fill="{color}"/>')
        lines.append(f'<text x="{x+50}" y="{y-8:.1f}" text-anchor="middle" class="label">{value}</text>')
        lines.append(f'<text x="{x+50}" y="{y0+plot_h+28}" text-anchor="middle" class="small">{esc(label)}</text>')
    lines.append(f'<text x="{x0+plot_w/2}" y="330" text-anchor="middle" class="small">coded sources (n = {len(rows)})</text>')
    footer(lines)
    (OUT / "figure_literature_coverage.svg").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    benchmark_figure()
    simulation_figure()
    literature_figure()
