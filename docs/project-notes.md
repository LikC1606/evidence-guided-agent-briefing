# EGAB Project Notes

This note collects background material that is useful for maintainers but too detailed for the README.

## Evolution From Early Drafts

The early `SKILL.md` draft already defined the broad direction, but the current package goes further:

- It upgrades multi-round paper search into scholar-style evidence-guided agent briefing.
- It adds `paper_map.md`, `literature_review_brief.md`, `human_review_decisions.md`, and `agent_context.md` lineage.
- It strengthens contradiction search, recency sweep, and citation chasing requirements.
- It integrates MinerU and Docling as local full-text parsing layers for retained papers.
- It formalizes a review-first, compile-to-agent-second bridge.

## Current Value

EGAB is valuable because it:

- Turns literature search into experiment-decision preparation.
- Lets human or proxy review enter the downstream agent workflow through durable artifacts.
- Prevents baseline and experiment phases from repeatedly rediscovering the same literature context.
- Converts literature work from a one-off chat output into reusable project assets.

## Future Extensions

Possible extensions:

- Connect real retrieval scripts or APIs more tightly to search plans and search logs.
- Add a frontend review interface to reduce the cost of editing review memos.
- Visualize the evidence chain across `source_docs/`, `parsed_docs/`, and `paper_notes/`.
- Evaluate `agent_context.md` or verified-policy briefs on multiple real downstream tasks.

## Repository Structure Notes

Core files and directories:

- `SKILL.md`: agent-facing execution rules.
- `agents/openai.yaml`: runtime/frontend skill metadata.
- `references/internal-routing.md`: internal routing and integration boundaries.
- `references/`: workflow, templates, schema notes, and integration references.
- `scripts/`: CLI helpers, gates, aggregators, curation, report generation, and pipeline scripts.
- `schemas/`: machine-checkable JSON schemas.
- `configs/`: repair templates and missing-check registry.
- `examples/minimal/`: offline synthetic fixture for reproducibility checks.
- `docs/quickstart.md`: short collaborator path.
- `docs/collaborator-handoff.md`: operational handoff.
- `docs/repository-map.md`: current repository path inventory.

Parser-specific references:

- `references/mineru-integration.md`: MinerU scientific-PDF parser integration.
- `references/docling-integration.md`: Docling broad-format and fallback parser integration.
- `docs/mineru-demo.md`: minimal parser demo.
- `docs/parser-backend-comparison.md`: parser backend comparison.

For the current authoritative file inventory, prefer `docs/repository-map.md` over this historical note.
