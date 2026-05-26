# Evidence-Guided Agent Briefing Ablation Protocol

Use this protocol to test whether `evidence-guided-agent-briefing` (EGAB) improves DeepScientist behavior on the same research task through evidence-to-policy briefing.

## Core comparison

Run two isolated arms:

- `control`: DeepScientist normal route without EGAB artifacts
- `egab_brief`: EGAB first, then compile verified `policy_ir.json` and `agent_brief.md`, then route downstream

Both arms must use the same task contract, constraints, runtime budget, and allowed data.
The downstream agent remains free-route in both arms. EGAB supplies route priors and pivot rules, not a fixed candidate list.

## Scaffold

Create an ablation directory with:

```bash
scripts/create_literature_ablation.py <ablation_root> \
  --objective "<same objective>" \
  --decision "<same decision target>" \
  --constraints "<shared constraints>" \
  --budget "<shared budget>" \
  --profile auto \
  --start-treatment
```

This creates:

```text
<ablation_root>/
  task_contract.md
  ablation_manifest.json
  no_literature/
    README.md
    run_log.md
    outputs_manifest.json
    final_summary.md
  with_literature/
    README.md
    run_log.md
    outputs_manifest.json
    final_summary.md
    quest/                         # if --start-treatment
  evaluation/
    rubric.md
    metrics.schema.json
    metrics.json
    comparison_report.md
    human_interventions.md
```

## Isolation rules

- Do not copy files between arms.
- The control arm must not read EGAB memo, `policy_ir.json`, `agent_brief.md`, `agent_context.md`, or handoff files from the treatment arm.
- The treatment arm should only pass downstream through verified `agent_brief.md` and compatibility handoff artifacts.
- Current control/treatment endpoint results must not be used to recompile or reorder the treatment brief for the same ablation.
- Record all human interventions in `evaluation/human_interventions.md`.

## Budget controls

Use equal budgets for both arms:

- wall-clock time
- tool calls or command count
- maximum failed runs
- maximum human interventions
- maximum search/retrieval rounds

Record both:

- total treatment cost including evidence-guided-agent-briefing
- downstream treatment cost after evidence-guided-agent-briefing

## Metrics

Recommended quality metrics:

- baseline correctness
- experiment plan specificity
- literature grounding
- risk awareness
- reproducibility
- decision usefulness

Recommended efficiency metrics:

- wall-clock minutes
- tool calls / commands
- failed runs
- repeated searches
- human interventions
- time to first valid baseline

Recommended route-mechanism metrics:

- frontier adoption rate when `policy_ir.json` is available
- invalid proposal rate
- repeated failed-route rate
- pivot latency after failed route family
- route entropy
- time to best score

Recommended auditability metrics:

- `policy_ir.json` verifier pass rate
- context manifest pass rate
- evidence-to-brief consistency errors
- valid-run inclusion/exclusion counts

## Judging

Prefer blind comparison when possible:

1. Fill each arm's `final_summary.md`.
2. Copy summaries into a judge prompt without arm labels.
3. Score with `evaluation/rubric.md`.
4. Only reveal labels after scores are recorded.

## Interpretation

A single ablation is a case study, not a general proof.
For stronger evidence, repeat across at least three task families or three random seeds.

Good outcomes for evidence-guided-agent-briefing include:

- fewer wrong baselines
- clearer experiment order
- fewer repeated searches
- better evidence traceability
- earlier identification of risks and non-routes

Bad or mixed outcomes to preserve:

- literature setup cost dominates short tasks
- brief contains stale or irrelevant papers
- downstream agent overtrusts unverified literature
- human review gives treatment arm unfair extra information

## Valid-run curation

Before paper-facing tables, define inclusion/exclusion criteria in a durable protocol.

Include only runs with:

- complete status
- candidate rounds equal declared max rounds
- matched seeds across compared arms
- matched model/backend, budget, evaluator, task, and allowed edit surface
- passing context/artifact contract

Exclude or label separately:

- partial, stale, debug, smoke, retry, probe, or contaminated runs
- unmatched seeds
- runs where current ablation endpoint results influenced treatment-brief generation
- component comparisons with too few seeds for strong causal endpoint claims

Every excluded run should have a recorded exclusion reason.

## Claim boundaries

Supported claims must distinguish:

- endpoint evidence: task score, best@k, AUC-over-rounds, time-to-best
- process evidence: route metrics, invalid proposals, repeated failures, pivot behavior
- auditability evidence: verifier status, evidence IDs, exclusion log, context contract

Do not claim universal endpoint superiority from one task or unmatched component comparisons.
Do not claim independent human validation when only GPT proxy review was used.

## Multi-task aggregation

After filling `evaluation/metrics.json` for each case, aggregate cases with:

```bash
scripts/aggregate_literature_ablation.py <case_root_1> <case_root_2> <case_root_3> \
  --output-dir <summary_dir> \
  --overwrite
```

The aggregation report should be used for default-routing decisions, not any single case alone.
