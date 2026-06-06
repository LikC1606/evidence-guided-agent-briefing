# Evidence-Guided Agent Briefing

Evidence-Guided Agent Briefing（EGAB）is a pre-execution layer for studying and compiling explicit priors for autonomous research agents.

EGAB converts task context, researcher insight, literature-derived priors, retrieved evidence, and reviewed decisions into auditable agent-facing artifacts:

- `agent_brief.md`: concise execution guidance for the downstream agent.
- `policy_ir.json`: machine-checkable route policy with evidence IDs, risks, pivot rules, and claim boundaries.
- arm-isolated mounts: matched `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` experiment inputs.

## Why It Exists

Recent AI-scientist systems can propose hypotheses, edit code, execute experiments, analyze feedback, and iterate. Although their implementations differ, they share the structure of budget-constrained sequential search over research actions: an initial state is selected, scientific knowledge and observed results are incorporated, and subsequent actions are chosen under limited compute, time, or API budgets.

This makes the initial state of the search scientifically important. Existing systems often use literature, memory, feedback, or human goals inside a larger agent loop, but they rarely isolate a researcher- or literature-derived insight as a controlled pre-run prior.

EGAB therefore studies a narrower question:

> Can human/literature insight be injected as an explicit, auditable prior before autonomous research search begins?

EGAB is not a literature-search tool or another full AI scientist. It is an evidence-to-policy compiler for testing whether a better starting prior improves route choice, auditability, and early-budget search behavior. The motivation is analogous to warm-start Bayesian optimization: when evaluations are expensive, prior information can improve sample efficiency.

## Quick Start

```bash
python -m pip install -e .
egab doctor
egab self-test
egab pipeline-gate examples/minimal/task --overwrite
```

For the full collaborator workflow, see `docs/quickstart.md`.

## Core Workflow

```text
task context + researcher insight + literature prior + retrieved evidence + reviewed memo
        ↓
agent_brief.md + policy_ir.json
        ↓
arm-isolated downstream execution
        ↓
process metrics + endpoint metrics + claim boundary
```

Primary experiment arms:

| Arm | Input | Purpose |
|---|---|---|
| `NO_BRIEF` | no EGAB artifacts | cold-start baseline |
| `FREE_TEXT_BRIEF` | prose evidence summary | controls for extra text/context |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` + `policy_ir.json` | tests structured policy prior |

Optional diagnostic arms include `SEARCH_ONLY` and `IRRELEVANT_BRIEF`.

## What EGAB Checks

- retrieval quality and task relevance;
- memo-to-brief evidence grounding;
- `policy_ir.json` schema and route taxonomy;
- arm isolation and artifact hashes;
- valid-run curation before endpoint aggregation;
- separation between process evidence and endpoint evidence.

## Current Evidence Boundary

Supported:

- EGAB improves auditability, artifact isolation, and evidence traceability.
- EGAB enables matched-arm tests of no-brief, prose-brief, and verified-policy conditions.
- Some experiments show improved early search efficiency or route control.

Not supported by the tool alone:

- universal endpoint-score improvement;
- independent human validation when only proxy model review is used;
- causal endpoint claims from unmatched or exploratory runs.

Current T3 strict matched-ablation summary: `docs/experiments/t3-gpt55-strict/README.md`.

## Key Documents

- Project initiation report: `docs/project-initiation-report.md`
- Method: `docs/evidence-to-policy-compiler.md`
- Quickstart: `docs/quickstart.md`
- Collaborator handoff: `docs/collaborator-handoff.md`
- CLI reference: `docs/cli-reference.md`
- Policy IR semantics: `docs/policy-ir-semantics.md`
- Ablation workflow: `docs/ablation-workflow.md`
- Experiment evidence audit: `docs/experiment-evidence-audit.md`
- Pilot archive: `docs/experiments/three-arm-pilot-20260530.md`
- Cleanup inventory: `docs/local-artifact-inventory-20260603.md`
- Venue-readiness roadmap: `docs/venue-readiness-roadmap.md`

## Development Checks

```bash
make self-test
make check
make release-check
```

`egab self-test` and `make release-check` are the recommended local acceptance gates before sharing the repository.

## License and Citation

This project is released under the Apache-2.0 license. See `LICENSE`.

If you use EGAB in research, cite the repository metadata in `CITATION.cff`.
