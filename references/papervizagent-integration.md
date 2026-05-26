# PaperVizAgent Integration

Use this reference when `evidence-guided-agent-briefing` should turn the reviewed literature layer into figure briefs for human-facing documents such as papers, reports, whitepapers, or project documentation.

PaperVizAgent is treated as an optional figure-candidate generator, not as a source of evidence. The literature brief and retained paper notes remain the evidence source of truth.

## Purpose

Use PaperVizAgent after or alongside `literature_review_brief.md` when the literature pass has enough structure to propose figures that help a human understand:

- the task and method landscape
- benchmark and dataset relationships
- baseline families and comparison routes
- evidence-backed limitations or failure modes
- recommended experiment or documentation flow

The goal is to create figure candidates for human review. Do not let generated figures silently change the literature conclusions.

## Supported figure classes

Use two broad classes, matching the public PaperVizAgent task style:

- `diagram`: conceptual, methodological, taxonomy, pipeline, evidence map, or comparison schematic.
- `plot`: quantitative chart generated from real data or explicitly marked placeholder data.

Prefer `diagram` for evidence-guided agent briefing outputs unless verified numeric data already exists.

## When to use

Use this integration when:

- the user asks for human-facing documents or publication-quality visual aids
- a literature review brief needs one or more explanatory figures
- a paper or report section would benefit from a method landscape diagram
- benchmark, baseline, or failure-mode relationships are hard to understand in prose
- the task needs a PaperVizAgent-ready prompt bundle for external generation

Do not use when:

- the literature brief is still too weak to support a figure
- the only needed output is `agent_context.md`
- the figure would imply unverified causal or quantitative claims
- the document contains confidential content that should not be sent to external APIs

## Workflow placement

Recommended order:

1. Complete search, triage, retained paper notes, and `literature_review_brief.md`.
2. Create `human_figures/figure_intents.md` with one intent per candidate figure.
3. Generate `human_figures/papervizagent_handoff.md` from the reviewed brief and figure intents.
4. Run PaperVizAgent externally or manually using the handoff prompt.
5. Store generated candidates under `human_figures/candidates/<figure_id>/`.
6. Review each candidate against evidence, caption, and document purpose.
7. For `plot`, rerun or regenerate the final chart from verified data/code.
8. Record accepted exports and rejected candidates in `human_figures/figure_status.md`.

Use:

```bash
scripts/generate_papervizagent_handoff.py literature/task-bootstrap/<task_slug> --figure-id fig1 --task-type diagram --overwrite
```

This script creates or refreshes the handoff files. It does not install or run PaperVizAgent.

## Durable artifacts

For task slug `<task_slug>`, optional figure artifacts live under:

```text
literature/task-bootstrap/<task_slug>/human_figures/
  figure_intents.md
  papervizagent_handoff.md
  figure_review_checklist.md
  figure_status.md
  candidates/<figure_id>/
    source_prompt.md
    candidate_notes.md
    candidate_*.png
    candidate_*.svg
    candidate_*.pdf
  final/<figure_id>/
    figure.png
    figure.svg
    figure.pdf
    caption.md
    provenance.md
```

## Evidence discipline

Every accepted figure must record:

- source literature artifact: usually `literature_review_brief.md` plus specific `paper_notes/`
- intended document surface: `brief|paper|report|whitepaper|slides|docs`
- figure class: `diagram|plot`
- claim the figure supports
- caption text
- verification status: `unreviewed|needs_revision|accepted|rejected`
- reviewer notes

For diagrams:

- verify that arrows, module names, and grouping match retained evidence
- mark speculative relationships clearly
- avoid implying dominance or causality unless evidence supports it

For plots:

- require a real data path or explicitly mark `placeholder_data: true`
- require a plotting script or notebook path before final acceptance
- compare plotted values against the source data before release
- never accept a purely image-generated quantitative chart as final evidence

## PaperVizAgent handoff contract

A handoff should include:

- task objective
- document audience and surface
- figure class: `diagram` or `plot`
- figure intent and main message
- method/context text extracted from the literature brief
- candidate caption
- constraints: academic style, readable labels, no unsupported claims
- evidence anchors: retained papers or brief sections to respect
- forbidden content: unverified results, invented numbers, decorative clutter
- output expectations: multiple candidates, editable/vector preferred when possible

For `plot`, the handoff must also include:

- data source path
- variable definitions
- metric units
- baseline/reference definitions
- uncertainty or seed handling
- instruction that all final numbers must be regenerated from data/code

## Review checklist

Before a figure is accepted for a human-facing document, check:

- Does it match the literature brief and retained paper notes?
- Is the main message understandable in a few seconds?
- Are all labels, arrows, and categories grounded in the brief?
- Does the caption avoid adding claims not present in the evidence?
- Is uncertainty or speculation visually marked?
- For plots, do values match the source data and plotting code?
- Is the figure readable after likely document downscaling?
- Is the style restrained enough for academic or technical documents?

## Relationship to downstream skills

`evidence-guided-agent-briefing` creates the figure evidence and handoff layer.

`figure-polish` should still be used when a generated or manually plotted figure becomes durable, publication-facing, or must be rendered-inspected-revised before final use.
