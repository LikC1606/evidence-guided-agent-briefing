#!/usr/bin/env python3
"""Generate PaperVizAgent-ready handoff artifacts from a evidence-guided agent briefing task."""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

VALID_TASK_TYPES = {"diagram", "plot"}
VALID_SURFACES = {"brief", "paper", "report", "whitepaper", "slides", "docs"}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def section(text: str, heading_pattern: str) -> str:
    lines: list[str] = []
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if in_section and lines:
                break
            in_section = bool(re.search(heading_pattern, heading, re.I))
            continue
        if in_section:
            lines.append(line)
    return "\n".join(lines).strip()


def first_non_placeholder(value: str, fallback: str) -> str:
    value = value.strip()
    if not value or re.fullmatch(r"<.*>", value):
        return fallback
    return value


def extract_task_objective(brief: str) -> str:
    return first_non_placeholder(section(brief, r"task objective|confirmed task framing"), "<one sentence task objective>")


def extract_context(brief: str) -> str:
    chunks = []
    for pattern, title in [
        (r"topic clusters", "Topic clusters"),
        (r"retained papers", "Retained papers"),
        (r"contradictions|limitations", "Contradictions and limitations"),
        (r"recommended route", "Recommended route"),
        (r"open questions", "Open questions"),
    ]:
        body = section(brief, pattern)
        if body:
            chunks.append(f"### {title}\n\n{body}")
    if chunks:
        return "\n\n".join(chunks)
    return "<paste or summarize method/context text from memo_for_review.md or reviewed_memo_v2.md>"


def render_intents(figure_id: str, task_type: str, surface: str) -> str:
    data_source = "<required source data path>" if task_type == "plot" else "none"
    plot_code = "<required plotting code path before final acceptance>" if task_type == "plot" else "none"
    return f"""# Human-Facing Figure Intents

These are proposed figures for human-readable documents. They are not evidence.

## Figure `{figure_id}`

- Figure class: `{task_type}`
- Target surface: `{surface}`
- Audience: <who will read this>
- Main message: <one sentence>
- Evidence anchors: `literature_review_brief.md`; add specific `paper_notes/<paper_id>.md` paths
- Candidate caption: <caption draft>
- Data source path: {data_source}
- Plot code path: {plot_code}
- Risks of misinterpretation: <what the figure must avoid>
"""


def render_handoff(task_root: Path, figure_id: str, task_type: str, surface: str) -> str:
    brief_path = task_root / "reviewed_memo_v2.md"
    if not brief_path.is_file():
        brief_path = task_root / "memo_for_review.md"
    if not brief_path.is_file():
        brief_path = task_root / "literature_review_brief.md"
    decisions_path = task_root / "human_review_decisions.md"
    brief = read_text(brief_path)
    decisions = read_text(decisions_path)
    task_objective = extract_task_objective(brief)
    context = extract_context(brief)
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    plot_requirements = """
## Plot-only requirements

- Data source: <path to CSV/JSON/table or experiment artifact>
- Variable definitions: <x, y, grouping, metric, units>
- Baseline/reference definitions: <baseline or control>
- Uncertainty handling: <seed spread, CI, error bars, or none>
- Final chart must be regenerated or verified from data/code before acceptance.
""" if task_type == "plot" else """
## Plot-only requirements

Not applicable for this `diagram` request.
"""
    reviewed_decisions = decisions.strip() or "<no human_review_decisions.md content found; treat as unreviewed first-pass handoff>"
    return f"""# PaperVizAgent Handoff

Generated: `{generated}`

## Purpose

Generate candidate figures for human review. Do not invent evidence, unsupported relationships, or final quantitative values.

## PaperVizAgent task type

`{task_type}`

## Task objective

{task_objective}

## Figure request

- Figure ID: `{figure_id}`
- Figure class: `{task_type}`
- Target surface: `{surface}`
- Main message: <one sentence for the candidate figure>

## Method and context text

{context}

## Human review decisions to respect

{reviewed_decisions}

## Caption draft

<write a concise caption that states what the figure shows without adding unsupported claims>

## Evidence anchors

- `{brief_path.name}`
- Add specific `paper_notes/<paper_id>.md` paths before final acceptance.

## Constraints for candidate generation

- Academic, restrained style suitable for human-facing research documents.
- Make the main message clear in a few seconds.
- Labels and arrows must match the literature brief.
- Mark speculative links as speculative.
- Do not add unverified papers, methods, metrics, numbers, or causal claims.
- Prefer editable/vector output when available; PNG candidates are acceptable for review.
- Produce multiple candidates if the external PaperVizAgent run supports it.
{plot_requirements}
## Suggested external PaperVizAgent use

Use this handoff as the source text/caption bundle in PaperVizAgent. Select `{task_type}` as the task type. Store outputs under `human_figures/candidates/{figure_id}/` and review them with `figure_review_checklist.md`.
"""


def render_checklist(task_type: str) -> str:
    plot_note = """## Plot checks

- [ ] Data source path exists or placeholder status is explicit.
- [ ] Plotting code path exists before final acceptance.
- [ ] Plotted values match source data.
- [ ] Units, baselines, and uncertainty are explicit.
""" if task_type == "plot" else """## Plot checks

- [ ] Not applicable, or convert to `plot` workflow if numeric values are shown.
"""
    return f"""# Figure Review Checklist

## Evidence checks

- [ ] Figure matches `literature_review_brief.md`.
- [ ] Figure matches cited `paper_notes/`.
- [ ] Caption adds no unsupported claims.
- [ ] Speculative links are marked as speculative.
- [ ] Generated figure did not change the literature conclusion.

{plot_note}
## Readability checks

- [ ] Main message is clear in a few seconds.
- [ ] Labels are readable after document downscaling.
- [ ] Layout avoids decorative clutter.
- [ ] Color choices remain understandable in grayscale or color-vision-deficient viewing.
- [ ] Candidate is suitable for the intended human-facing surface.
"""


def render_status(figure_id: str, task_type: str, surface: str) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return f"""# Human Figure Status

- Generated: `{generated}`
- Figure workflow status: `handoff_ready`
- PaperVizAgent run status: `not_run`
- Current figure ID: `{figure_id}`
- Figure class: `{task_type}`
- Target surface: `{surface}`
- Candidate directory: `human_figures/candidates/{figure_id}`
- Final directory: `human_figures/final/{figure_id}`
- Verification status: `unreviewed`
- Notes: Handoff generated from evidence-guided agent briefing artifacts; candidates still need evidence and readability review.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--figure-id", default="fig1")
    parser.add_argument("--task-type", choices=sorted(VALID_TASK_TYPES), default="diagram")
    parser.add_argument("--surface", choices=sorted(VALID_SURFACES), default="brief")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    human_figures = task_root / "human_figures"
    writes = {
        human_figures / "figure_intents.md": render_intents(args.figure_id, args.task_type, args.surface),
        human_figures / "papervizagent_handoff.md": render_handoff(task_root, args.figure_id, args.task_type, args.surface),
        human_figures / "figure_review_checklist.md": render_checklist(args.task_type),
        human_figures / "figure_status.md": render_status(args.figure_id, args.task_type, args.surface),
        human_figures / "candidates" / args.figure_id / "source_prompt.md": render_handoff(task_root, args.figure_id, args.task_type, args.surface),
        human_figures / "candidates" / args.figure_id / "candidate_notes.md": "# Candidate Notes\n\n- Candidate source: PaperVizAgent external run\n- Review decision: `unreviewed|needs_revision|accepted|rejected`\n- Notes: <fill after inspecting candidates>\n",
    }

    for path, content in writes.items():
        wrote = write_text(path, content, args.overwrite)
        print(f"{'Wrote' if wrote else 'Skipped existing file'}: {path}")

    (human_figures / "final" / args.figure_id).mkdir(parents=True, exist_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
