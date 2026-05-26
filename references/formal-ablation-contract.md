# Formal EGAB Ablation Contract

This contract defines when an Evidence-Guided Agent Briefing run can be used as a paper-facing ablation.

## Intervention Definition

The EGAB treatment is a document-only pre-execution intervention with a versioned policy artifact:

1. retrieve scholarly, implementation, documentation, and local benchmark evidence
2. archive evidence and rejected sources
3. score and balance retained evidence by route family
4. capture human or proxy-model review constraints
5. generate and verify `policy_ir.json`
6. generate `agent_brief.md`
7. let the downstream agent freely optimize after reading the brief

The downstream agent must remain free to choose routes. EGAB may guide route selection through evidence, but it must not hard-code a route policy outside the brief.

## Valid Comparison

Use this comparison for the main ablation:

- `CONTROL_FREE`: downstream agent receives no EGAB document
- `FULL_BRIEF_FREE`: downstream agent receives EGAB-generated `agent_brief.md`, backed by verified `policy_ir.json`

Both arms must use the same benchmark, model provider, budget, seed policy, time limit, metric parser, launcher, and allowed edit scope.

## Disallowed Differences

A run is not valid for formal analysis if the treatment changes any of these outside the skill:

- benchmark code
- experiment runner
- route-policy code
- seed derivation
- metric parsing
- timeout or budget logic
- data, tokenizer, evaluator, or scoring script
- downstream launcher semantics

Debug runs with these changes must be marked as excluded and rerun from the frozen downstream stack.

## Required EGAB Artifacts

A valid treatment run should archive:

- `evidence_registry.json`
- `policy_ir.json` with `contract_version = egab.policy_ir.v1`
- `evidence_scores.json`
- `rejected_sources.json`
- `balanced_evidence_selection.json`
- `route_family_coverage.json`
- `review_constraints_used.json`
- `agent_brief.md`
- retrieval logs or raw source records sufficient to audit source provenance

If proxy-model review is used, label it as proxy review, not human review.

## Versioned Contracts

Paper-facing packages should validate:

- `policy_ir.json` against `egab.policy_ir.v1`
- route-trajectory summaries against `egab.route_trajectory.v1`
- valid-run curation summaries or valid-run CSVs against `egab.valid_run_curation.v1`

Use:

```bash
scripts/validate_egab_contracts.py \
  --policy-ir <task_root>/policy_ir.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --valid-run-csv <curation_dir>/<table_name>_valid_runs.csv
```

Schema validation does not replace semantic consistency checks. Run `scripts/verify_policy_ir_artifacts.py <task_root>` before mounting the brief.

## Claim Boundary

EGAB evidence supports route selection, implementation feasibility, workflow quality, and auditability.
It does not prove endpoint improvement by itself.

Endpoint claims require equal-budget downstream runs. Stronger claims require replicated seeds or repeated matched tasks.

After the first tested round, measured benchmark feedback overrides literature priors. If a literature-backed route underperforms, the downstream agent should pivot rather than repeat minor variants.
