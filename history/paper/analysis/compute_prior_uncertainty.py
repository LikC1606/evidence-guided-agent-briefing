"""Compute descriptive uncertainty summaries and main-paper SVGs.

This is a zero-call analysis of frozen arm totals.  Intervals are 95% Wilson
intervals for each arm and Newcombe intervals for independent proportions;
they are descriptive because the cohorts use separate generations and are
not a common randomized population.
"""
from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path

from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper" / "analysis" / "results"
FIGURES = ROOT / "paper" / "figures"
FIGURES.mkdir(parents=True, exist_ok=True)


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe(k_a: int, n_a: int, k_b: int, n_b: int) -> tuple[float, float]:
    """Newcombe score interval for p_a - p_b from Wilson limits."""
    a_lo, a_hi = wilson(k_a, n_a)
    b_lo, b_hi = wilson(k_b, n_b)
    return (a_lo - b_hi, a_hi - b_lo)


ROWS = [
    # study, model, label, a successes/n, b successes/n
    ("factorial", "DeepSeek", "both − none", 12, 12, 1, 12),
    ("factorial", "GLM-Flash", "both − none", 12, 12, 2, 12),
    ("factorial", "DeepSeek", "both − mapping", 12, 12, 6, 12),
    ("factorial", "GLM-Flash", "both − mapping", 12, 12, 10, 12),
    ("field / inapplicable", "DeepSeek", "boundary − action", 16, 16, 12, 16),
    ("field / inapplicable", "GLM-Flash", "boundary − action", 16, 16, 16, 16),
    ("field / inapplicable", "DeepSeek", "boundary − none", 16, 16, 14, 16),
    ("field / inapplicable", "GLM-Flash", "boundary − none", 16, 16, 16, 16),
    ("open prior", "DeepSeek", "boundary − topical", 16, 16, 16, 16),
    ("open prior", "GLM-Flash", "boundary − topical", 16, 16, 16, 16),
    ("revision / inverse", "DeepSeek", "acceptance − source", 20, 24, 22, 24),
    ("revision / inverse", "GLM-Flash", "acceptance − source", 18, 24, 24, 24),
    ("revision / inverse", "DeepSeek", "report − source", 18, 24, 22, 24),
    ("revision / inverse", "GLM-Flash", "report − source", 0, 24, 24, 24),
]


def write_summary() -> Path:
    out = RESULTS / "prior_uncertainty_summary.csv"
    fields = [
        "study", "model", "contrast", "a_success", "a_n", "a_rate",
        "a_wilson_low", "a_wilson_high", "b_success", "b_n", "b_rate",
        "b_wilson_low", "b_wilson_high", "delta", "delta_newcombe_low",
        "delta_newcombe_high",
    ]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for study, model, contrast, ka, na, kb, nb in ROWS:
            alo, ahi = wilson(ka, na)
            blo, bhi = wilson(kb, nb)
            dlo, dhi = newcombe(ka, na, kb, nb)
            w.writerow({
                "study": study, "model": model, "contrast": contrast,
                "a_success": ka, "a_n": na, "a_rate": ka / na,
                "a_wilson_low": alo, "a_wilson_high": ahi,
                "b_success": kb, "b_n": nb, "b_rate": kb / nb,
                "b_wilson_low": blo, "b_wilson_high": bhi,
                "delta": ka / na - kb / nb,
                "delta_newcombe_low": dlo, "delta_newcombe_high": dhi,
            })
    return out


def svg_header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.title{font-size:20px;font-weight:600}.label{font-size:13px}.small{font-size:11px}.axis{stroke:#374151;stroke-width:1}.grid{stroke:#d1d5db;stroke-width:1}.arrow{stroke:#2563eb;stroke-width:2;fill:none;marker-end:url(#arrow)}.dash{stroke:#9ca3af;stroke-width:1.5;stroke-dasharray:6 5;fill:none}</style>',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#2563eb"/></marker></defs>',
        f'<text x="24" y="30" class="title">{html.escape(title)}</text>',
    ]


def framework_figure() -> Path:
    width, height = 860, 370
    lines = svg_header(width, height, "A prior is useful when it discriminates a live decision")
    boxes = [
        (35, 115, 150, 72, "Prior gap", "what is unresolved"),
        (225, 115, 150, 72, "Decision leverage", "which route changes"),
        (415, 115, 150, 72, "Public check", "what can separate"),
        (605, 115, 150, 72, "Reversible update", "what changes next"),
    ]
    for x, y, w, h, head, sub in boxes:
        lines.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#eef5fb" stroke="#2563eb"/>')
        lines.append(f'<text x="{x+w/2}" y="{y+29}" text-anchor="middle" class="label">{head}</text>')
        lines.append(f'<text x="{x+w/2}" y="{y+51}" text-anchor="middle" class="small">{sub}</text>')
    for x1, x2 in ((185, 225), (375, 415), (565, 605)):
        lines.append(f'<line x1="{x1}" y1="151" x2="{x2-8}" y2="151" class="arrow"/>')
    lines.append('<path d="M 680 187 C 680 275, 110 275, 110 187" class="arrow"/>')
    lines.append('<text x="395" y="300" text-anchor="middle" class="small">disagreement should preserve a legal alternative and trigger a logged pivot</text>')
    lines.append('<path d="M 300 115 C 300 63, 110 63, 110 115" class="dash"/>')
    lines.append('<text x="205" y="54" text-anchor="middle" class="small">misfit: truthful material can select the wrong target</text>')
    lines.append('<path d="M 490 187 C 490 340, 800 340, 800 187" class="dash"/>')
    lines.append('<text x="645" y="354" text-anchor="middle" class="small">missing check execution leaves recovery unobserved</text>')
    lines.append('</svg>')
    out = FIGURES / "decision_boundary_framework.svg"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def effect_figure() -> Path:
    rows = []
    with (RESULTS / "prior_uncertainty_summary.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            # Keep the most interpretable six contrasts for a readable main figure.
            if r["contrast"] in {"both − none", "boundary − action", "boundary − none", "boundary − topical", "acceptance − source"}:
                rows.append(r)
    # Order by study, then model, preserving paired model comparisons.
    order = {"factorial": 0, "field / inapplicable": 1, "open prior": 2, "revision / inverse": 3}
    rows.sort(key=lambda r: (order[r["study"]], r["contrast"], r["model"]))
    width, height = 920, 650
    x0, x1, top, row_h = 415, 850, 78, 30
    lines = svg_header(width, height, "Descriptive contrast intervals across the four frozen studies")
    for tick in (-1, -0.5, 0, 0.5, 1):
        x = x0 + (tick + 1) / 2 * (x1 - x0)
        lines.append(f'<line x1="{x:.1f}" y1="55" x2="{x:.1f}" y2="{top + row_h*len(rows)+8}" class="grid"/>')
        lines.append(f'<text x="{x:.1f}" y="48" text-anchor="middle" class="small">{tick:+.1f}</text>')
    zero = x0 + 0.5 * (x1 - x0)
    lines.append(f'<line x1="{zero:.1f}" y1="55" x2="{zero:.1f}" y2="{top + row_h*len(rows)+8}" class="axis"/>')
    prev = None
    for i, r in enumerate(rows):
        y = top + i * row_h
        if r["study"] != prev:
            lines.append(f'<text x="24" y="{y-7}" class="label" font-weight="600">{html.escape(r["study"])}</text>')
            prev = r["study"]
        label = f'{r["model"]}: {r["contrast"]}'
        lines.append(f'<text x="35" y="{y+13}" class="small">{html.escape(label)}</text>')
        lo = float(r["delta_newcombe_low"]); hi = float(r["delta_newcombe_high"]); d = float(r["delta"])
        sx = lambda v: x0 + (v + 1) / 2 * (x1 - x0)
        lines.append(f'<line x1="{sx(lo):.1f}" y1="{y+8}" x2="{sx(hi):.1f}" y2="{y+8}" stroke="#2563eb" stroke-width="2"/>')
        lines.append(f'<circle cx="{sx(d):.1f}" cy="{y+8}" r="4" fill="#1d4ed8"/>')
        lines.append(f'<text x="875" y="{y+12}" class="small">{int(r["a_success"])}/{int(r["a_n"])} − {int(r["b_success"])}/{int(r["b_n"])}</text>')
    lines.append(f'<text x="{(x0+x1)/2:.1f}" y="{height-12}" text-anchor="middle" class="small">difference in success proportion; dots and bars are descriptive 95% Newcombe intervals</text>')
    lines.append('</svg>')
    out = FIGURES / "prior_effect_intervals.svg"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    summary = write_summary()
    framework = framework_figure()
    effects = effect_figure()
    manifest = {
        "status": "zero_call_descriptive_uncertainty",
        "summary": str(summary.relative_to(ROOT)),
        "figures": [str(framework.relative_to(ROOT)), str(effects.relative_to(ROOT))],
        "interval": "95% Wilson arm intervals; Newcombe difference intervals",
        "rows": len(ROWS),
    }
    (RESULTS / "prior_uncertainty_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
