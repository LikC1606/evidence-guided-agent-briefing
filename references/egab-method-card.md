# EGAB Method Card

## Method Identity

**Evidence-Guided Agent Briefing (EGAB)** is an evidence-to-policy compiler for autonomous research agents.
It is **not a prompt-only skill** and should not be described as merely “adding literature context.”

EGAB converts project context, external evidence, and review constraints into a verified route-policy artifact before downstream experimentation. The downstream agent remains free to optimize; EGAB supplies auditable search priors, risk controls, and pivot rules.

Route policies are task-context aware. EGAB may use a domain pack when local context explicitly matches that domain, but non-matching tasks derive route families from retained task-local evidence and task-context anchors rather than from a fixed nanoGPT, GQA, optimizer, or MolecularNet route library.

## Inputs

- Task objective, benchmark, metric direction, budget, and allowed edit surface.
- Local project context, including baseline, constraints, failure modes, and public task artifacts.
- Scholarly, implementation, documentation, GitHub, and local evidence.
- Human or proxy review actions that promote, demote, forbid, or constrain route families.
- Optional leakage-safe prior feedback that is explicitly pre-existing or pre-registered.

## Outputs

- `project_context.md` and `task_context.json`: task-understanding and benchmark-fit contract.
- `evidence_registry.json`: retained evidence with typed source roles and evidence IDs.
- `policy_ir.json`: machine-readable evidence-to-policy object using `egab.policy_ir.v1`.
- `agent_brief.md`: compact downstream control input compiled from the reviewed decision surface.
- `route_trajectory_summary.json`: post-run route-mechanism audit using `egab.route_trajectory.v1`.
- `valid_run_summary.json`: paper-facing valid-run curation using `egab.valid_run_curation.v1`.
- `excluded_runs_audit.csv`: explicit reasons for excluding partial, stale, unmatched, or contaminated runs.
- `failure_diagnosis.json`: heuristic failure analysis using `egab.failure_diagnosis.v1`.

## Contract Versions

- `egab.policy_ir.v1`: route-policy IR schema for evidence cards, route clusters, review actions, pivot rules, avoid list, abstention, and claim boundaries.
- `egab.route_trajectory.v1`: route-level search behavior schema for frontier adoption, invalid proposal rate, repeat failure rate, pivot latency, route entropy, and time-to-best.
- `egab.valid_run_curation.v1`: valid-run curation schema for matched seeds, included rows, excluded rows, arms, and claim tier.
- `egab.failure_diagnosis.v1`: heuristic failure diagnosis schema for retrieval mismatch, weak route compilation, brief ignored, invalid proposal, endpoint variance, post-hoc contamination, and valid-run curation risk.

Validate contracts with:

```bash
scripts/validate_egab_contracts.py \
  --policy-ir <task_root>/policy_ir.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --valid-run-csv <curation_dir>/<table_name>_valid_runs.csv \
  --failure-diagnosis <analysis_dir>/failure_diagnosis.json
```

## Intended Use

Use EGAB when a research agent needs evidence-grounded pre-execution route priors and the run must remain auditable.
Good targets include free-route AutoResearch or DeepScientist-style experiments where baseline choice, method route, risk controls, and post-run claim discipline matter.

EGAB is strongest when:

- the task has a clear benchmark and metric contract;
- external evidence can inform route priority;
- the downstream agent has freedom to choose routes;
- artifacts must be inspected, verified, and defended in a paper.

For cross-domain use, route-family names and priorities should be inspectable in `route_family_coverage.json` and `policy_ir.json`. If the route families look like a mismatched domain pack, treat that as retrieval or compilation failure rather than as valid guidance.

## Non-Use Cases

Do not use EGAB as:

- a generic paper summarizer;
- a fixed candidate-list generator;
- a way to inject current control-arm results into treatment guidance;
- a substitute for matched seeds, equal budgets, or real endpoint evaluation;
- evidence of human-in-the-loop validation when no real human edits or scores the artifacts.

## Supported Claims

EGAB can support these claims when artifacts and valid-run curation pass:

- EGAB provides a versioned, auditable evidence-to-policy layer for autonomous research agents.
- EGAB changes or constrains downstream search trajectories through route priors, avoid lists, and pivot rules.
- EGAB can improve workflow quality, route discipline, and search-efficiency analysis under matched budgets.
- EGAB can support endpoint comparisons only when seeds, budgets, model/backend, evaluator, and task protocol are matched.
- EGAB can expose abstention states when evidence is insufficient for a strong route.

## Unsupported Claims

EGAB **does not support universal endpoint superiority** from a single benchmark, single seed, or unmatched comparison.

Unsupported claims include:

- EGAB universally improves final task score.
- EGAB has independent human validation when review is only proxy review.
- GPT proxy review is equivalent to human expert review.
- Retrieval evidence alone proves endpoint improvement.
- Post-run audit results justify changing the treatment brief inside the same ablation.

If GPT reviews the memo, label it as **proxy review**, not independent human validation.
Post-run route trajectory or endpoint results **must not be used to recompile the treatment brief for the same ablation**.

## Failure Taxonomy

Use this taxonomy when analyzing EGAB failures:

- **retrieval mismatch**: searched evidence is off-task, too generic, stale, or mismatched to the benchmark regime.
- **weak route compilation**: retained evidence exists but route clusters, priorities, pivot rules, or avoid lists are vague or non-actionable.
- **brief ignored**: the downstream agent receives the brief but does not use its route policy or evidence IDs in proposals.
- **invalid proposal**: the downstream agent proposes patches or plans that crash, violate constraints, or produce non-comparable outputs.
- **endpoint variance**: route behavior improves but final score is noisy or dominated by seed/task variance.
- **post-hoc contamination**: current ablation endpoint results influence treatment brief generation, route ranking, or inclusion criteria.
- **valid-run curation risk**: exclusions, partial runs, or unmatched comparisons dominate the included evidence.

Run the deterministic diagnostic helper after post-run artifacts exist:

```bash
scripts/diagnose_egab_failures.py \
  --policy-ir <task_root>/policy_ir.json \
  --rejected-sources <task_root>/rejected_sources.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --local-feedback <task_root>/local_feedback.json
```

The diagnostic is heuristic. It supports failure analysis and debugging; it does not prove endpoint causality.

## Review Boundary

Human review means a real human edits, approves, or scores the review surface.
Proxy review means another model reviews the memo or route policy.
Only claim human-in-the-loop behavior when real human action is recorded.

## Paper-Facing Interpretation

Report three evidence surfaces separately:

- endpoint evidence: score, best@k, AUC-over-rounds, and time-to-best;
- workflow/process evidence: route trajectory, invalid proposal rate, repeated failure rate, pivot latency, and artifact pass rate;
- auditability evidence: schema validation, verifier status, evidence IDs, valid-run curation, and exclusion log.

The strongest conservative claim is:

> EGAB turns external evidence into a verified route-policy initialization layer for autonomous research agents, improving auditability and enabling mechanism-level analysis of search behavior under matched budgets.
