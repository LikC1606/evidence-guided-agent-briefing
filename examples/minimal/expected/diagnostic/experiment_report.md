# EGAB Experiment Report

- Experiment: `structure_vs_prose_minimal_diagnostic`
- Objective: Show how diagnostic arms are recorded for mechanism-only reporting.
- Included valid rows: 3
- Excluded rows: 0
- Matched seeds: 1
- Preflight verified: `True`

## Artifacts

- `protocol`: `examples/minimal/expected/diagnostic/experiment_protocol.json`
- `valid_run_summary`: `examples/minimal/expected/valid_run_summary.json`
- `process_metrics`: `examples/minimal/expected/process_metrics_by_arm.json`
- `endpoint_metrics`: `examples/minimal/expected/endpoint_metrics_by_arm.json`
- `endpoint_comparison`: `examples/minimal/expected/endpoint_comparison/matched_arm_comparison.json`
- `process_comparison`: `examples/minimal/expected/process_comparison/matched_arm_comparison.json`

## Arms

| arm |
|---|
| NO_BRIEF |
| FREE_TEXT_BRIEF |
| VERIFIED_POLICY_BRIEF |

## Diagnostic Arms

| arm | analysis role | artifact contract |
|---|---|---|
| IRRELEVANT_BRIEF | diagnostic_only | Plausible but task-irrelevant negative-control brief only. |
| SEARCH_ONLY | diagnostic_only | Retained evidence summaries only; no memo review, agent_brief.md, or policy_ir.json. |

## Primary Comparison

- Main contrast: `FREE_TEXT_BRIEF` -> `VERIFIED_POLICY_BRIEF`
- Rationale: Isolate verified policy structure beyond equivalent prose evidence context.

## Evidence Pool Control

- Source: `same_retained_evidence_registry`
- Free-text arm: `FREE_TEXT_BRIEF`
- Verified-policy arm: `VERIFIED_POLICY_BRIEF`
- require_matching_evidence_fingerprint: `True`
- Purpose: Control for evidence volume/content so the primary contrast isolates verified policy structure.

## Diagnostic Comparisons

- Contrast: `IRRELEVANT_BRIEF` -> `VERIFIED_POLICY_BRIEF`
  - Purpose: Detect generic verbosity or placebo-brief effects.
  - Claim scope: mechanism diagnostic, not primary endpoint superiority
- Contrast: `SEARCH_ONLY` -> `VERIFIED_POLICY_BRIEF`
  - Purpose: Separate retrieval-only evidence from reviewed policy compilation.
  - Claim scope: mechanism diagnostic, not primary endpoint superiority

## Endpoint Paired Comparisons

| metric | matched seeds | delta treatment-control | mean improvement | 95% CI | direction |
|---|---:|---:|---:|---:|---|
| best_at_1 | 1 | -0.03 | 0.03 | [0.03, 0.03] | lower_is_better |
| auc_at_1 | 1 | -0.03 | 0.03 | [0.03, 0.03] | lower_is_better |
| best_at_2 | 1 | -0.04 | 0.04 | [0.04, 0.04] | lower_is_better |
| auc_at_2 | 1 | -0.035 | 0.035 | [0.035, 0.035] | lower_is_better |

## Process Paired Comparisons

| metric | matched seeds | delta treatment-control | mean improvement | 95% CI | direction |
|---|---:|---:|---:|---:|---|
| invalid_proposal_rate | 1 | 0 | 0 | [0, 0] | lower_is_better |
| repeat_failure_rate | 1 | 0 | 0 | [0, 0] | lower_is_better |
| route_entropy | 1 | -1 | -1 | [-1, -1] | higher_is_better |
| time_to_best_round | 1 | 0 | 0 | [0, 0] | lower_is_better |

## Claim Boundary

- This protocol tests structure-vs-prose process control before universal endpoint superiority.
- Endpoint claims require matched seeds, equal budgets, and benchmark-specific uncertainty reporting.
- Proxy review is not independent human validation.

## Reproducibility Checklist

- Protocol contract present: `True`
- Valid-run curation present: `True`
- Process metrics present: `True`
- Endpoint metrics present: `True`
- Paired comparison present: `True`
- Process paired comparison present: `True`
- Proxy review is not human validation: `True`

## Reporting Rule

Use endpoint comparisons only for matched-budget endpoint claims; use process metrics for mechanism claims.
