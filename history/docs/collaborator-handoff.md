# Evidence-Guided Experiment Planning Collaborator Handoff

> 历史交接说明（2026-10-11）：以下流程不再是当前论文实验安排。
> 项目研究已暂停；状态见 [RESEARCH_STATUS.md](RESEARCH_STATUS.md)。

This is the operational path for the simplified, document-only skill. The
repository keeps the historical `EGAB` CLI and route-policy pipeline for
compatibility. The historical paper experiment profile uses prior cards, a rendered
`AGENTS.md`, a free-route agent, and a replayable belief ledger.

## Primary Workflow

### 1. Lock the task

Create or verify `task_context.json` (and, when useful for humans,
`project_context.md`). Record the objective, endpoint and direction, observable
controls, legal edits, forbidden information, budget, required runtime reads,
coverage targets, challenge/holdout reserve, and mandatory finalization rule.
Do not include hidden labels, evaluator internals, sibling-arm artifacts, or
current ablation outcomes.

### 2. Freeze sources and cards

Save short UTF-8 source snapshots under `source_snapshots/`. For every source,
record its locator, snapshot hash, and exact passages. Draft three to seven
cards in `prior_cards.json`; every card needs a claim, distinguishable rival,
cheapest legal test, expected observation, falsification, applicability, and
abstention condition. A source title or abstract alone is not passage-verified
evidence. Label model review as `proxy review`, not independent human
validation.

### 3. Render and validate the treatment artifact

```bash
egab prior-render <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json --output-dir <task_root> \
  --overwrite

egab prior-free-text <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --match-agents <task_root>/AGENTS.md --output-dir <task_root> \
  --overwrite

egab prior-validate <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --manifest <task_root>/prior_manifest.json \
  --free-text-prior <task_root>/free_text_prior.md \
  --free-text-manifest <task_root>/free_text_manifest.json \
  --native-manifest <task_root>/native_manifest.json \
  --require-reviewed
```

Only the rendered `AGENTS.md` is agent-visible in `STRUCTURED_PRIOR`; only
`free_text_prior.md` is visible in `FREE_TEXT`. Keep
`prior_cards.json`, source snapshots, review material, `prior_manifest.json`,
mount manifests, and legacy policy files verifier-only. Check the manifest's
task-contract, bundle, rendered-document, and source fingerprints before the
first run.

After staging each clean run workspace, audit the actual agent-visible tree:

```bash
egab prior-workspace-audit \
  --workspace <run_root>/workspace \
  --arm <NATIVE|FREE_TEXT|STRUCTURED_PRIOR> \
  --bundle <task_root>/prior_cards.json \
  --manifest <arm_manifest.json> \
  --task-contract <task_root>/task_context.json \
  --output <run_root>/prior_workspace_audit.json
```

The output must remain verifier-side. Do not launch if the recursive scan
reports forbidden names, sibling-document hashes, bundle/snapshot copies,
protocol signatures, or external symlinks.

### 4. Maintain the verifier-side feedback ledger

```bash
egab prior-ledger init \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --output <run_root>/belief_ledger.json \
  --arm STRUCTURED_PRIOR --seed <seed>

egab prior-ledger append \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --ledger <run_root>/belief_ledger.json \
  --event <run_root>/events/round-001.json

egab prior-ledger annotate \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --ledger <run_root>/belief_ledger.json \
  --annotation-manifest <run_root>/annotation_provenance.json
```

Each event records action, cost, observation quality, expected/actual
discrimination, target cards, design tags, state transitions, evidence
references, and override reasons. Invalid or ambiguous observations cannot
change a card state. Use a finalization event with explicit remaining
uncertainties; do not issue another measurement after it.

Do not mount this ledger into `NATIVE` or `FREE_TEXT`. A common harness should
derive events from raw action/feedback traces for every arm. If deterministic
mapping is impossible, freeze an annotation rubric, blind annotators to arm,
double-annotate a pre-declared sample, and report agreement.
The annotation provenance must bind the frozen rubric and raw trace hashes.

### 5. Freeze an outcome-blind task cohort

Build the complete task catalog before screening and ensure it contains no
outcome, score, arm, delta, or effect fields. Initialize the review spec with
`egab prior-cohort init`, have an independent human or domain expert review
every mechanically eligible identity, then run `egab prior-cohort evaluate`.
Do not count copied roots as independent tasks or use pilot outcomes to choose
among candidates. Continue only with a `ready` cohort.

When expanding the catalog with the bundled program-optimization candidate,
run `egab prior-task-vectorization`, catalog only the resulting
`agent_workspace`, and keep `verifier_bundle` outside every agent mount. A
materializer `ready` result confirms hashes, hygiene, and evaluator separation;
it is not independent review. Never add its measured endpoint to the cohort
catalog.

For the failure-attribution candidate, run `egab prior-task-whoandwhen` against
a local A2P checkout. Catalog only its generated `agent_workspace`. Keep the
source audit, reserve identities, final labels, and evaluator in
`verifier_bundle`; the public calibration labels may remain visible. The final
endpoint uses strict joint agent-and-step equality and counts every frozen case,
including missing or invalid predictions.

For the CIFAR-10 candidate, provide both an audited MLAgentBench checkout and an
already-present official dataset to `egab prior-task-cifar10`; the command must
not download data. Catalog it only after full materialization succeeds. The
agent may see training/calibration labels and final images, but final labels,
source indices, parser, and replication reserve stay verifier-only. Freeze the
10-epoch ceiling together with wall-clock, hardware, dependencies, and seeds.

For the CPU text-classification candidate, run `egab prior-task-yelp` only on
the pinned local Hugging Face snapshot. The materializer verifies all three
source hashes and uses a label/text-independent index ranking. Catalog only its
`agent_workspace`; final labels, source indices, parser, source provenance, and
replication reserve stay in `verifier_bundle`. Freeze the Python, NumPy, SciPy,
scikit-learn, CPU, wall-clock, seed, and action-budget settings across arms.

### 6. Use matched three-arm execution

For each task/seed block, create clean workspaces and randomize arm order:

| Arm | Agent-visible addition | Role |
|---|---|---|
| `NATIVE` | none | secondary cold-start baseline |
| `FREE_TEXT` | evidence-equivalent prose | content/extra-text control |
| `STRUCTURED_PRIOR` | rendered falsifiable cards | primary structure test |

Hold model/backend, prompt, tools, task instance, seed, launcher, evaluator,
allowed edits, and all budgets fixed. The primary comparison is
`STRUCTURED_PRIOR` versus `FREE_TEXT`; compare both with `NATIVE` secondarily.
Use matched seeds and equal budget for every paired block. Current endpoint
outcomes **must not use current ablation endpoint results** to rewrite the prior
for that same comparison.

### 7. Aggregate process and endpoint evidence

Create a JSON or JSONL run index with required `bundle`, `ledger`, `manifest`,
`workspace`, and `workspace_audit` paths. Include `task_contract` and
`visible_prior` for full artifact validation, then run:

```bash
egab prior-metrics <analysis_dir>/run_index.jsonl \
  --output-dir <analysis_dir>/information_efficiency \
  --primary-arm STRUCTURED_PRIOR --comparison-arm FREE_TEXT \
  --horizon-fraction 0.5 --require-matched --require-frozen-artifacts --overwrite
```

The primary process metric is `DRIY@half-budget`: weighted resolved claim/rival
distinctions divided by measured cost. Report coverage, matched yield,
redundancy, post-contradiction repeats, pivot latency, challenge/holdout
coverage, finalization compliance, endpoint score, and audit failures in
separate tables. The metric helper fails closed on malformed artifacts; it does
not silently curate favorable rows.
Under `--require-frozen-artifacts`, the aggregator replays every workspace
scan and emits `contract_gate_pass`; use its summary as the confirmatory
`--contract-report`.

Record benchmark-native outcomes with
`schemas/prior_endpoint_observations.schema.json`, then run:

```bash
egab prior-endpoints \
  --observations <analysis_dir>/endpoint_observations.json \
  --run-index <analysis_dir>/run_index.jsonl \
  --process-report <analysis_dir>/information-efficiency/information_efficiency_by_arm.json \
  --output <analysis_dir>/endpoint_analysis.json
```

Freeze each task's endpoint direction and practical/harm thresholds before
execution. Keep raw evaluator artifacts and parser/evaluator hashes. The tool
does not average incompatible endpoint units across tasks; it uses within-task
matched deltas and an equal-task sign test. Supply the result to
`prior-gate --endpoint-report`; otherwise a successful gate remains
`process_only`.

Before external runs, execute `egab prior-pilot`. Freeze the pair count,
practical-effect threshold, and harm threshold with `egab prior-power`; evaluate
the launch and paper gates with `egab prior-gate`. These tools may narrow the
claim or require more pre-declared blocks, but they must not choose tasks from
pilot endpoint results or recompile cards for the same ablation.
Bind the task catalog, cohort specification/report, pilot gate, power plan, all
three arm artifacts, execution settings, and evaluator/parser implementations
with `egab prior-freeze`. Launch only when it returns `ready` with
`launch_authorized=true`.

## Reproducibility Checklist

- `task_context.json` and optional `project_context.md` match the task;
- `prior_cards.json`, source snapshots, `AGENTS.md`, and `prior_manifest.json`
  pass the validator;
- the review type is recorded as human review or proxy review;
- every run has a task/arm/seed identity and clean mount audit;
- every ledger replays from the frozen card state and stays within budget;
- endpoint and process summaries use the same valid-run/exclusion table;
- `excluded_runs_audit.csv` records every omitted run and reason;
- paper claims link to hashes, ledgers, metrics, and the exclusion log.

`make check` remains the repository acceptance gate. `egab self-test` covers the
legacy minimal pipeline and diagnostic-arm pipeline/batch gates; those checks
are compatibility smoke tests, not evidence for the simplified paper claim.

## Claim Boundary

Supported artifact claims are that the method represents source-grounded insight
as falsifiable cards, preserves a free legal action space, and makes feedback
and provenance auditable. A process improvement without an endpoint improvement
supports workflow-control language only. A post-run diagnostic does not prove endpoint causality. Proxy review is not independent human validation.

Do not claim universal endpoint superiority, cross-task generalization, or
automatic card-construction reliability until the pre-registered confirmatory
protocol has been completed.

## Compatibility Profile (Legacy Only)

Some downstream integrations still require the older evidence-to-policy
compiler. Keep this path separate from the primary document-only intervention.
It may produce `memo_for_review.md`, `reviewed_memo_v2.md`, `policy_ir.json`,
`agent_brief.md`, `route_trajectory_summary.json`, `valid_run_summary.json`, and
`failure_diagnosis.json`, but those artifacts must be labeled compatibility
outputs and linked to the new prior manifest when used together.

The historical workflow remains available for existing consumers:

```bash
scripts/run_default_briefing_pipeline.py <task_root> --project-root <project_root> --overwrite
scripts/update_literature_status.py <task_root> --review-status reviewed
scripts/compile_reviewed_memo_to_brief.py <task_root> --overwrite
scripts/verify_policy_ir_artifacts.py <task_root>
scripts/analyze_route_trajectory.py <run_dir_1> <run_dir_2> --output-dir <analysis_dir>
scripts/curate_valid_runs.py \
  --input-csv <integrated_run_summary.csv> --output-dir <curation_dir> \
  --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF \
  --claim-tier primary_matched
scripts/diagnose_egab_failures.py --pipeline-gate-report <report.json>
scripts/validate_egab_contracts.py --policy-ir <task_root>/policy_ir.json
```

When comparing that legacy surface, use `--control-arm FREE_TEXT_BRIEF` and
`--treatment-arm VERIFIED_POLICY_BRIEF`, and keep `NO_BRIEF` secondary. Do not
describe `policy_ir.json` as the structured-prior treatment in the simplified
paper.
