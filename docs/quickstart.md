# Evidence-Guided Experiment Planning Quickstart

> 历史工具说明（2026-10-11）：以下流程保留用于复现，不是当前实验计划。
> 项目研究已暂停；状态见 [RESEARCH_STATUS.md](RESEARCH_STATUS.md)。

This is the shortest reproducible path for a collaborator to use the
**Evidence-Guided Experiment Planning** skill on a budgeted scientific-agent
task. `EGAB` remains the package and CLI name for compatibility.

## Primary Skill Profile

### 1. Install and inspect the example

Run from the repository root:

```bash
python -m pip install -e .
egab doctor
egab self-test
```

`egab doctor` reports `console_root_match` and `installed_project_root`; fix a
stale editable install before freezing any run.

The checked-in chemistry example contains a task contract, four reviewed prior
cards, frozen source snapshots, the structured document, an evidence-equivalent
prose document, and all three arm manifests.

### 2. Freeze the task, sources, and cards

Create `task_context.json` before looking at current-ablation outcomes. It must
lock the objective, benchmark-native endpoint and direction, legal action and
edit spaces, feedback interface, budgets, finalization rule, and forbidden
information. Build 3-7 falsifiable cards in `prior_cards.json`; every card needs
an exact frozen source span, claim, rival, cheapest legal test, applicability,
falsification, abstention, transfer limits, and pre-run state.

Do not use hidden labels, evaluator internals, sibling-arm files, or current
control/treatment results. Human review is optional. Record a model review as
`proxy_reviewed`, not independent human validation, and freeze that status
before execution.

### 3. Render the two evidence-equivalent documents

```bash
egab prior-render examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json --overwrite

egab prior-free-text examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json \
  --match-agents examples/activescibench-chem/AGENTS.md \
  --output-dir examples/activescibench-chem --overwrite

egab prior-validate examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json \
  --agents examples/activescibench-chem/AGENTS.md \
  --manifest examples/activescibench-chem/prior_manifest.json \
  --free-text-prior examples/activescibench-chem/free_text_prior.md \
  --free-text-manifest examples/activescibench-chem/free_text_manifest.json \
  --native-manifest examples/activescibench-chem/native_manifest.json \
  --require-reviewed
```

Mount only `AGENTS.md` in `STRUCTURED_PRIOR`, only `free_text_prior.md` in
`FREE_TEXT`, and neither in `NATIVE`. Keep card JSON, manifests, source
snapshots, `native_manifest.json`, review material, legacy `policy_ir.json`, and sibling-arm output
verifier-only. The prose manifest records its own hash plus the relative
visible-word difference from the structured document.

Audit each staged agent-visible workspace before execution. Store the report
outside that workspace:

```bash
egab prior-workspace-audit \
  --workspace <run_root>/workspace \
  --arm <NATIVE|FREE_TEXT|STRUCTURED_PRIOR> \
  --bundle <task_root>/prior_cards.json \
  --manifest <arm_manifest.json> \
  --task-contract <task_root>/task_context.json \
  --output <run_root>/prior_workspace_audit.json
```

The recursive audit rejects verifier-only files, sibling-arm documents,
renamed bundle/snapshot copies, verifier protocol signatures, and external
symlinks. Run it after staging mounts and before the first agent action.

### 4. Run the adaptive public-feedback state

Initialize one card-indexed runtime for each `ADAPTIVE_PRIOR` task/seed run,
then initialize the arm-invariant public scaffold. Use the same frozen producer,
adapter configuration, budget, baseline, and public checker for all four arms:

```bash
egab prior-runtime init \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --direction <higher|lower> \
  --baseline-score <public_baseline_score> \
  --output-dir <run_root>/adaptive

egab prior-study init \
  --task-id <task_id> --run-id <run_id> --arm ADAPTIVE_PRIOR \
  --budget <budget> --budget-unit <unit> --direction <higher|lower> \
  --baseline-score <public_baseline_score> \
  --adapter-id <adapter_id> --adapter-version <adapter_version> \
  --adapter-executable scripts/build_public_feedback_envelope.py \
  --adapter-config <adapter_config.json> \
  --public-output-dir <run_root>/workspace/public \
  --verifier-output-dir <run_root>/verifier \
  --runtime-state <run_root>/adaptive/prior_runtime_state.json \
  --portfolio <run_root>/adaptive/candidate_portfolio.json

egab prior-feedback \
  --action <run_root>/verifier/public_action.json \
  --public-feedback <run_root>/verifier/benchmark_public_feedback.json \
  --config <adapter_config.json> \
  --public-feedback-source <benchmark_public_checker> \
  --output <run_root>/verifier/public_feedback_envelope.json

egab prior-study update \
  --state <run_root>/workspace/public/public_run_state.json \
  --binding <run_root>/verifier/public_feedback_binding.json \
  --envelope <run_root>/verifier/public_feedback_envelope.json \
  --adapter-executable scripts/build_public_feedback_envelope.py \
  --adapter-config <adapter_config.json> \
  --runtime-state <run_root>/adaptive/prior_runtime_state.json \
  --portfolio <run_root>/adaptive/candidate_portfolio.json --overwrite

egab prior-study validate \
  --state <run_root>/workspace/public/public_run_state.json \
  --binding <run_root>/verifier/public_feedback_binding.json \
  --adapter-executable scripts/build_public_feedback_envelope.py \
  --adapter-config <adapter_config.json> \
  --runtime-state <run_root>/adaptive/prior_runtime_state.json \
  --portfolio <run_root>/adaptive/candidate_portfolio.json
```

The benchmark public checker must emit
`egab.benchmark_public_feedback.v1`. Freeze its executable hash inside an
`egab.public_feedback_adapter_config.v1` file before execution. The producer
combines that feedback with a pre-observation `egab.public_action_record.v1`
and applies only frozen card thresholds. It projects public payload fields into
the envelope; it never reads hidden endpoint output. The `public_only` field is
an auditable assertion, not proof by itself, so keep the public checker and
adapter config hash-bound in every run.

For `NATIVE`, `EVIDENCE_PROSE`, and `STATIC_CARDS`, run `prior-study init` and
`update` without `--runtime-state` or `--portfolio`; their action records must
have empty `target_card_ids`, and normalized feedback must have empty
`card_measurements`. All arms receive the same `public_run_state.json` / `.md`
fields and candidate-retention behavior. The verifier-only binding contains the
arm identity; the agent-visible state does not.

Updates are contiguous, producer-bound, and replay-protected. Valid public
measurements can support or contradict a card through frozen thresholds;
ambiguous, invalid, or missing feedback cannot change card state. Explicit
retirement or reactivation requires a separately validated envelope and must
not be inferred from a noisy scalar. A finalize event closes the public state,
runtime, and portfolio together.

`prior-study update` refreshes `public_run_state.md` for every arm and
`prior_planning_view.md` only for `ADAPTIVE_PRIOR`. Keep feedback envelopes,
`public_feedback_binding.json`, `belief_ledger.json`, hidden labels, evaluator
state, sibling-arm outputs, and final endpoint results verifier-only. Retired
and contradicted routes lose recommendation influence but remain legal, and
outside-prior branches remain available.

### 5. Run the deterministic protocol pilot

```bash
egab prior-pilot --output-dir artifacts/prior-protocol-pilot
egab prior-metrics artifacts/prior-protocol-pilot/run_index.json \
  --output-dir artifacts/prior-protocol-pilot/metrics \
  --require-matched --require-frozen-artifacts
```

The pilot exercises correct prior, prose, no-prior, deliberately wrong prior,
feedback override, anchored-prior negative control, and inefficient all-pairs
behavior. It must pass action-space, leakage, replay, pivot, DRIY, redundancy,
challenge, holdout, and finalization checks. It is a mechanics fixture, not
paper-facing endpoint evidence.

### 6. Initialize and update verifier-side run ledgers

Create one clean workspace per task/arm/seed. The harness, not the control-arm
agent, owns this ledger. For a structured run:

```bash
egab prior-ledger init \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --output <run_root>/belief_ledger.json \
  --arm STRUCTURED_PRIOR --seed 1

egab prior-ledger append \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --ledger <run_root>/belief_ledger.json \
  --event <run_root>/round_event.json

egab prior-ledger annotate \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --ledger <run_root>/belief_ledger.json \
  --annotation-manifest <run_root>/annotation_provenance.json
```

Use the same logging contract for every arm. Valid feedback overrides the
static prior; ambiguous, invalid, or missing observations cannot change a card
state. The last action must follow the frozen finalization rule.

Never mount a card-indexed ledger into `NATIVE` or `FREE_TEXT`. Derive all arm
ledgers from retained raw traces with one deterministic mapping. If annotation
requires judgment, freeze the rubric, blind annotators to arm, double-annotate
a pre-declared sample, and report agreement.
The annotation provenance records the frozen rubric hash, raw trace hash,
annotator identity, mode, arm blinding/invariance, double-annotation rate, and
agreement result. It is mandatory under `--require-frozen-artifacts`.

For `FREE_TEXT`, initialize with `free_text_manifest.json`,
`--visible-prior free_text_prior.md`, and `--structured-reference AGENTS.md`.
For `NATIVE`, initialize with `native_manifest.json` and no visible-prior flag.

### 7. Freeze the task cohort, power, and go/no-go decisions

Pilot paired deltas may estimate variance, task heterogeneity, and within-task
seed correlation. They must not select confirmatory tasks, rewrite cards, or
change the primary metric.

To add the bundled outcome-free program-optimization candidate, materialize its
agent and verifier surfaces before rebuilding the complete catalog:

```bash
egab prior-task-vectorization \
  --output-root <candidate_assets>/mlagentbench-vectorization-v1

egab prior-study-vectorization-smoke \
  --output-root <artifacts>/vectorization-mechanics-smoke

egab prior-vectorization-autoresearch \
  --output-root <artifacts>/vectorization-search \
  --repeats 24 --rounds 3 --freeze-only

egab prior-vectorization-autoresearch \
  --output-root <artifacts>/vectorization-search \
  --repeats 24 --rounds 3 --resume

egab prior-task-cifar10 \
  --source-root <MLAgentBench_checkout> \
  --dataset-root <cifar_root> \
  --output-root <candidate_assets>/mlagentbench-cifar10-v1

egab prior-task-yelp \
  --dataset-root <pinned_huggingface_snapshot> \
  --output-root <candidate_assets>/yelp-review-full-hardened-v3 \
  --train-rank-offset 35000 --test-rank-offset 20000

egab prior-task-whoandwhen \
  --source-root <A2P_checkout> \
  --output-root <candidate_assets>/whoandwhen-attribution-v1

egab task-root-hygiene \
  --task-root <candidate_assets>/mlagentbench-vectorization-v1/agent_workspace \
  --fail-on-blocked

egab task-root-hygiene \
  --task-root <candidate_assets>/mlagentbench-cifar10-v1/agent_workspace \
  --fail-on-blocked

egab task-root-hygiene \
  --task-root <candidate_assets>/yelp-review-full-hardened-v3/agent_workspace \
  --fail-on-blocked

egab task-root-hygiene \
  --task-root <candidate_assets>/whoandwhen-attribution-v1/agent_workspace \
  --fail-on-blocked

egab task-catalog \
  --output-dir <registration>/expanded_task_catalog \
  --catalog-json <registration>/task_catalog.json \
  --task-root <candidate_assets>/mlagentbench-vectorization-v1/agent_workspace \
  --task-root <candidate_assets>/mlagentbench-cifar10-v1/agent_workspace \
  --task-root <candidate_assets>/yelp-review-full-hardened-v3/agent_workspace \
  --task-root <candidate_assets>/whoandwhen-attribution-v1/agent_workspace
```

Mount only `agent_workspace` while the agent acts. Keep `verifier_bundle` and
all endpoint reports outside that mount. Select exactly the arm-specific files
declared by `study_bundle` and never mount the whole bundle. The materializer
freezes source and evaluator hashes, validates the checker-bound feedback
adapter and matched prior manifests, rejects self-reported timing, checks
correctness before timing, and locks Python/NumPy/thread settings. The smoke
runs one unchanged baseline observation and finalization through all four arms;
it does not call a model or open the endpoint. `ready` and smoke success mean
mechanically valid, not independently reviewed, cohort-selected,
launch-approved, or efficacious. Do not copy its verifier endpoint into the
candidate catalog.

The Who&When materializer accepts only the Algorithm-Generated source subset,
audits all 126 source cases, excludes structural label/history conflicts, and
uses a fixed path-only split into public calibration, verifier-only evaluation,
and replication reserve cases. The agent sees the original question, answer,
and trajectory but not attribution labels or raw source identities. Strict
joint agent-and-step equality is the endpoint; missing and invalid predictions
remain in the denominator. Treat it as a hardened derivative, not an official
A2P score.

The CIFAR-10 materializer never downloads data and should be invoked only with
an existing official `cifar-10-batches-py` directory. It validates every batch
MD5 and the audited MLAgentBench task-source hashes, then partitions by frozen
split/index hashes without consulting labels or pixels. Training and public
calibration labels are agent-visible; final evaluation images are visible but
their labels and source indices are verifier-only, and the remaining official
test examples are held as replication reserve. `--check-only` verifies packaged
code, not dataset availability, and must not be cataloged as an executable task.

The Yelp Review Full materializer likewise performs no download. Point
`egab prior-task-yelp` at the pinned Hugging Face dataset snapshot. It verifies
the snapshot commit and Parquet hashes and selects a CPU-sized subset using only
a frozen split/index hash. In v2, the agent sees labeled training reviews but
only `case_id,text` for calibration and evaluation. Calibration labels and the
public scorer stay in `calibration_bundle`; final labels, source indices, the
strict JSONL parser, and a disjoint reserve stay in `verifier_bundle`. Treat the
resulting accuracy as a hardened derivative endpoint, not an official
leaderboard score.

Run the isolated autoresearch pilot only after materialization:

```bash
egab prior-yelp-autoresearch \
  --task-workspace <candidate_assets>/yelp-review-full-hardened-v3/agent_workspace \
  --calibration-bundle <candidate_assets>/yelp-review-full-hardened-v3/calibration_bundle \
  --prior-root assets/confirmatory_tasks/yelp-review-full/prior_v1 \
  --output-root <pilot>/search --repeats 6 --rounds 3 --freeze-only

egab prior-yelp-autoresearch \
  --task-workspace <candidate_assets>/yelp-review-full-hardened-v3/agent_workspace \
  --calibration-bundle <candidate_assets>/yelp-review-full-hardened-v3/calibration_bundle \
  --prior-root assets/confirmatory_tasks/yelp-review-full/prior_v1 \
  --output-root <pilot>/search --repeats 6 --rounds 3 --resume

egab prior-yelp-autoresearch-score \
  --search-root <pilot>/search \
  --task-root <candidate_assets>/yelp-review-full-hardened-v3

egab prior-yelp-autoresearch-score \
  --search-root <pilot>/search --verify-existing
```

The search runner receives no verifier path and cannot open the final endpoint.
Candidate code runs without network interfaces, with the host workspace hidden,
and sees calibration scores only through the harness. The separate scorer fails
closed until all matched arms have a frozen `search_complete.json`. The v3
runner uses all six arm-order permutations, executes round-major, and emits
verifier-only AST traces, belief ledgers, and information-efficiency reports.
Its repeat label is not a proposal-model sampling seed.

For the completed four-arm vectorization search, audit before opening any
verifier endpoint:

```bash
egab prior-vectorization-autoresearch-score \
  --search-root <vectorization_search_root> \
  --materialized-root <candidate_assets>/mlagentbench-vectorization-v1 \
  --output-root <endpoint_audit_root> --audit-only

egab prior-vectorization-autoresearch-score \
  --search-root <vectorization_search_root> \
  --materialized-root <candidate_assets>/mlagentbench-vectorization-v1 \
  --output-root <fresh_endpoint_root> \
  --analysis-contract configs/vectorization_endpoint_analysis_contract.json \
  --open
```

The analysis contract is a post-public-search, pre-endpoint addendum and limits
the result to a descriptive within-task claim. See
[vectorization-endpoint-scoring.md](vectorization-endpoint-scoring.md).

```bash
egab prior-cohort init \
  --catalog <registration>/task_catalog.json \
  --cohort-id <confirmatory_cohort_id> \
  --selection-seed <selection_seed> \
  --target-tasks 6 \
  --min-families 3 \
  --output <registration>/task_cohort_spec.json

# Complete every mechanically eligible row without consulting outcomes. Use
# reviewer_type=automated_preflight when no human review is requested, and
# approve the outcome-blind attestation before evaluation.
egab prior-cohort evaluate <registration>/task_cohort_spec.json \
  --output <registration>/task_cohort.json

egab prior-power \
  --pilot-deltas <development_pilot>/paired_deltas.json \
  --design-effect-size 0.4 \
  --practical-effect <delta_practical> \
  --harm-threshold <delta_harm> \
  --output <registration>/power_plan.json

egab prior-gate --stage pilot \
  --paired-deltas <development_pilot>/paired_deltas.json \
  --contract-report <development_pilot>/pilot_report.json \
  --practical-effect <delta_practical> \
  --harm-threshold <delta_harm> \
  --output <registration>/pilot_gate.json

egab prior-freeze <registration>/confirmatory_spec.json \
  --output <registration>/confirmatory_freeze.json
```

The default power guide is `n_pairs ~= 7.84 / d^2`: 32, 49, and 88 pairs for
`d=0.5`, `0.4`, and `0.3`. The confirmatory target remains 48-64 matched pairs
across at least six tasks unless the frozen power plan requires more.
Initialize the cohort before looking at pilot effects. The source catalog may
contain task identity, executability, profile, endpoint, and resource fields,
but no result, score, effect, delta, or arm-outcome fields. `prior-cohort`
requires a frozen candidate universe, complete human or automated-preflight
screening, unique task identities, and predeclared coverage. Use `--report-only` to write a blocked
gap report; never treat it as launch approval.
The study specification must use `egab.prior_confirmatory_spec.v1` and be
tracked by the same clean Git commit as every referenced input. `prior-freeze`
verifies the complete initial task workspace trees, all three task profiles,
source snapshots, model/backend settings,
prompt, tools, launcher, evaluator/parser, budget, task catalog, cohort
specification/report, annotation rubric, exclusions, power plan, and pilot
gate. The cohort-selected `task_id` and `task_family` pairs must exactly match
the study together with each `cohort_catalog_key` and `cohort_identity_hash`.
Do not launch unless the report is `ready` and
`launch_authorized=true`.

### 8. Run and aggregate the confirmatory arms

Use matched task/seed blocks with the same model, backend, tools, evaluator,
launcher, legal edits, retry policy, and equal budget. Randomize arm order. The
primary comparison is `STRUCTURED_PRIOR - FREE_TEXT` at the first half of the
declared budget; `NATIVE` is a secondary total-effect baseline.

Create a JSON or JSONL run index with `bundle`, `ledger`, `manifest`,
`workspace`, and `workspace_audit` for every run. Include `task_contract` and
`visible_prior` to enable full rendered-artifact validation. Then run:

```bash
egab prior-metrics <confirmatory>/run_index.json \
  --output-dir <confirmatory>/information-efficiency \
  --primary-arm STRUCTURED_PRIOR --comparison-arm FREE_TEXT \
  --horizon-fraction 0.5 --require-matched --require-frozen-artifacts

egab prior-confirmatory \
  --paired-deltas <confirmatory>/paired_deltas.json \
  --practical-effect <delta_practical> \
  --harm-threshold <delta_harm> \
  --output <confirmatory>/confirmatory_analysis.json

egab prior-endpoints \
  --observations <confirmatory>/endpoint_observations.json \
  --run-index <confirmatory>/run_index.json \
  --process-report <confirmatory>/information-efficiency/information_efficiency_by_arm.json \
  --output <confirmatory>/endpoint_analysis.json

egab prior-gate --stage confirmatory \
  --paired-deltas <confirmatory>/paired_deltas.json \
  --contract-report <confirmatory>/information-efficiency/information_efficiency_by_arm.json \
  --development-report <development_pilot>/pilot_report.json \
  --analysis-report <confirmatory>/confirmatory_analysis.json \
  --endpoint-report <confirmatory>/endpoint_analysis.json \
  --practical-effect <delta_practical> \
  --harm-threshold <delta_harm> \
  --output <confirmatory>/confirmatory_gate.json
```

`endpoint_observations.json` uses `egab.prior_endpoint_observations.v1`. Each
arm row records the task/seed identity, native endpoint value and direction,
task-local practical/harm thresholds, equal budget, task-contract and workspace
audit hashes, evaluator/parser hashes, execution fingerprint, and the hashed
raw result file. Invalid outputs remain as rows with `valid=false` and an
exclusion reason.

Report DRIY and secondary process metrics separately from task-native endpoint
metrics. Keep every invalid run and exclusion reason in the audit table. A
process improvement without endpoint improvement supports an information
allocation claim, not endpoint superiority. `prior-endpoints` preserves native
units and never pools raw values across tasks; it compares within-task matched
deltas against each task's frozen threshold and performs an exact task-level
sign test. The final gate emits `process_only` unless that report returns
`ENDPOINT_SUPPORTED`.

## Compatibility Profile (Legacy Only)

The remaining workflow supports existing evidence-to-policy integrations. It
uses `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`, and may produce
`memo_for_review.md`, `reviewed_memo_v2.md`, `policy_ir.json`, and
`agent_brief.md`. These artifacts and route diagnostics are not the primary
document-only intervention above and must not be substituted into its three-arm
analysis.

## 0. Optional Public Mirror Clone

If GitHub public downloads are unstable, use the mirror helper only for public repositories:

```bash
scripts/public_clone_mirror.sh --dry-run https://github.com/openai/codex.git /tmp/codex
scripts/public_clone_mirror.sh https://github.com/openai/codex.git /tmp/codex
```

Do not use mirrors for private repositories, authenticated URLs, tokens, or push/write operations. Private EGAB repository sync should use official GitHub or `gh api`.

## 1. Install and Check

Run from the EGAB repository root:

```bash
python -m pip install -e .
egab doctor
egab self-test
```

If `egab doctor` fails after moving or recloning the repository, reinstall with `python -m pip install -e .` from the current repo root. The `environment` block reports `installed_project_root` and `console_root_match` so stale editable installs are visible before downstream runs.

For development checks, use:

```bash
make check
```

If the goal is to improve the project with datasets before running expensive downstream ablations, generate the offline dataset suite plan:

```bash
egab datasets --output-dir artifacts/dataset-suite
```

Use `dataset_suite.json` and `dataset_suite.md` to decide which cheap retrieval, synthesis, and trace-regression gates should pass before using expensive AutoSOTA-style transfer tasks.

To turn existing EGAB run artifacts into a local regression dataset, run:

```bash
egab traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
```

This writes `internal_traces.jsonl` plus `internal_traces_manifest.json` for memo-to-brief and evidence-grounding regression tests.

Then run the first trace-quality gate:

```bash
egab trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
```

The gate checks reviewed-memo presence, brief presence, evidence-ID preservation, and claim-boundary preservation.
It also writes `trace_failure_report.json` and `trace_failure_report.md`, grouped by missing check, so weak traces can be used to improve the memo-to-brief compiler.

After changing the memo-to-brief compiler, replay the compiler on trace copies instead of mutating old runs:

```bash
egab trace-replay --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-replay
```

Use `compiler_replay_report.json` to check whether the current compiler improves strict trace-quality pass counts without rewriting the original experiment artifacts.

For a compiled task root, score whether the downstream-facing brief is executable enough:

```bash
egab retrieval-quality literature/task-bootstrap/demo-task
egab brief-quality literature/task-bootstrap/demo-task
```

`retrieval-quality` checks good rounds, multi-source coverage, implementation/non-paper coverage, negative/failure evidence, relevance, and provider errors. It also reports `repair_template_missing_checks`, using `configs/missing_check_registry.json`, so failed retrieval checks can be matched to repair guidance.
`brief-quality` checks policy linkage, task objective, route priority, explicit first route item presence, actionable route step and required primary-route supporting evidence IDs under the first route item, allowed edit surface and forbidden-edit guard under the first route item, budget/resource guard under the first route item, context fit under the first route item, metric/success guard under the first route item, scope guard that tests one reversible mechanism and forbids combining unrelated mechanisms, policy-anchored pivot rule under the first route item, failure-anchored risk control under the first route item, and policy-anchored claim boundary under the first route item, evidence traceability, and round policy. The JSON output includes `first_route_contract` plus `first_route_contract_complete` so reviewers and scripts can audit the first-route-local checks without reading the full brief. These are cheap pre-downstream gates, not endpoint evidence.

To run the full pre-downstream gate in one command:

```bash
egab protocol literature/task-bootstrap/demo-task \
  --experiment-name structure_vs_prose_demo \
  --objective "Test verified policy structure against prose evidence." \
  --seed 1 --seed 2 --seed 3 \
  --budget "100 rounds" \
  --task "Benchmark and split" \
  --metric "Primary score" \
  --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY \
  --overwrite
egab arm-artifacts literature/task-bootstrap/demo-task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab pipeline-gate literature/task-bootstrap/demo-task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab batch-gate literature/task-bootstrap --output-dir artifacts/batch-gate --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab batch-gate --print-config-example
egab batch-gate --init-repair-templates configs/my_repair_templates.json
egab batch-gate --validate-repair-templates configs/my_repair_templates.json
egab batch-gate literature/task-bootstrap --min-repair-template-coverage 1.0 --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

`egab protocol` freezes the matched three-arm `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` protocol before expensive runs, including an `evidence_pool_control` declaration that the prose and verified-policy arms use the same retained evidence pool. Passing `--diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY` to `egab protocol` records diagnostic-only arms and comparisons in `experiment_protocol.json`. `egab arm-artifacts` writes isolated mount artifacts for those arms under `arm_artifacts/`, including an empty-artifact declaration, a free-text evidence brief, verified-policy mount manifests with matching `evidence_fingerprint` values, per-arm `artifact_bundle_hash` values, and `artifact_hashes.csv` for downstream run logging. Passing the same diagnostic-arm flag additionally creates a task-irrelevant negative-control brief and a search-only evidence brief without memo review or policy compilation; both are verifier-checked to avoid policy leakage. `pipeline-gate --overwrite --diagnostic-arms ...` regenerates core and diagnostic arm artifacts after compiling `agent_brief.md` and `policy_ir.json`, then verifies the policy bundle and scores brief quality. It writes `pipeline_gate_report.json` and `pipeline_gate_report.md`, including Route Taxonomy Audit, Evidence Pool Audit, No-Brief Isolation Audit, Arm Manifest Schema Audit, and Diagnostic Arm Audit sections, and stops before compilation if retrieval quality fails.
`policy_ir.json` must include `route_taxonomy`. Use `mode=lm_static_pack` only when the task context or local artifacts explicitly match an LM/nanoGPT-style task; otherwise use `mode=dynamic_task_derived` so non-LM tasks are not evaluated with benchmark-specific route families.
`batch-gate` discovers multiple task roots and writes `batch_pipeline_gate_report.json`, `batch_pipeline_gate_report.md`, `batch_pipeline_gate_tasks.jsonl`, `batch_pipeline_gate_tasks.csv`, and `repair_plan.md` for collaborator-facing screening. With `--diagnostic-arms`, it forwards the diagnostic-arm request to every `pipeline-gate` run and reports diagnostic-arm status in JSON, CSV, and Markdown. Failed rows include priority, repair cost, failed-step score, missing checks, repair actions, route-taxonomy audit fields, evidence-pool audit fields, no-brief isolation fields, arm-manifest schema fields, first-route contract fields, and diagnostic-arm fields; the Markdown report includes Route Taxonomy Summary, Evidence Pool Summary, No-Brief Isolation Summary, Arm Manifest Schema Summary, First Route Contract Summary, and Diagnostic Arm Summary sections for multi-task screening. Route taxonomy mismatches are exported as `route_taxonomy_mismatch`; arm evidence fingerprint mismatches are exported as `evidence_pool_mismatch`; contaminated `NO_BRIEF` arms are exported as `no_brief_contamination`; malformed arm declarations or mount manifests are exported as `arm_manifest_schema`; all receive repair templates. `repair_plan.md` groups failed tasks by missing check, includes repair templates, and summarizes repair-template coverage over the failed checks in the current batch. The JSON report stores the same summary as `repair_template_coverage` for scripts and CI; `--min-repair-template-coverage <ratio>` fails the batch with `failed_step=repair_template_coverage` when coverage is too low. Run `--print-config-example` to inspect editable repair-template and registry examples. Edit `configs/repair_templates.json`, run `--init-repair-templates <json>`, or pass `--repair-templates <json>` to customize these templates; edit `configs/missing_check_registry.json` or pass `--missing-check-registry <json>` to customize the recommended-key registry. Schema details are in `docs/repair-template-schema.md`. Use `--validate-repair-templates <json>` before batch runs. Normal batch runs also precheck templates and stop before task execution with `failed_step=validate_repair_templates` if the file is invalid. Priorities are `P0` retrieval blocker, `P1` compile/policy blocker, `P2` brief-quality blocker, and `P3` passed. Use `--only-failed --min-priority P1` when exporting only actionable repair rows.
Single-task `pipeline-gate` Markdown also includes a First Route Contract Audit section with contract completion status, first-route source, required evidence IDs, required pivot rules, required claim boundaries, cited evidence IDs, and missing first-route-local checks.

## 2. Create a Clean Task Root

Use one clean EGAB artifact directory per task, seed group, or ablation condition:

```bash
egab init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors." \
  --benchmark "Benchmark and protocol name" \
  --metric "Primary metric and direction" \
  --budget "Round, token, time, or GPU budget"
```

Do not place hidden labels, evaluator internals, current control/treatment endpoint results, or stale winning routes into the task root.

## 3. Generate Evidence and Memo

Run the default briefing pipeline against the downstream project repository:

```bash
scripts/run_default_briefing_pipeline.py literature/task-bootstrap/demo-task \
  --project-root /path/to/downstream/project \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

Expected pre-review artifacts:

- `project_context.md`
- `task_context.json`
- `search_plan.md`
- `retrieval/raw_results.jsonl`
- `retrieval/retrieval_summary.json`
- `retrieval/nonpaper_sources/nonpaper_sources.json`
- `memo_for_review.md`

## 4. Review the Memo

Open `memo_for_review.md` and revise it before downstream use.

Allowed review modes:

- human review: a collaborator edits the memo directly;
- proxy review: a model proposes edits and the run is reported as GPT proxy review, not independent human validation.

The reviewed file should be saved as `reviewed_memo_v2.md`. Remove weak claims, irrelevant sources, unsupported route priorities, and any information that would leak current ablation results.

## 5. Compile the Agent Brief

After review, compile and verify the downstream-facing artifacts:

```bash
scripts/update_literature_status.py literature/task-bootstrap/demo-task \
  --review-status reviewed \
  --agent-context-status pending \
  --agent-context-freshness stale

scripts/compile_reviewed_memo_to_brief.py literature/task-bootstrap/demo-task --overwrite
egab verify literature/task-bootstrap/demo-task
egab retrieval-quality literature/task-bootstrap/demo-task
egab brief-quality literature/task-bootstrap/demo-task
egab pipeline-gate literature/task-bootstrap/demo-task --overwrite
```

`egab verify` is the CLI wrapper for `scripts/verify_policy_ir_artifacts.py`.

Expected post-review artifacts:

- `reviewed_memo_v2.md`
- `policy_ir.json`
- `agent_brief.md`
- `literature_status.md`

The downstream agent should read `agent_brief.md`. It should guide route priors and risk controls while leaving the agent free to optimize.

## 6. Run Matched Ablations

For treatment runs, mount or paste `agent_brief.md` before the downstream agent starts.

For control runs, do not expose `agent_brief.md`, `policy_ir.json`, searched evidence, memo files, or EGAB internal artifacts.

Before starting the downstream experiment, run a preflight isolation check:

```bash
egab preflight \
  --control /path/to/control-run-root \
  --treatment literature/task-bootstrap/demo-task \
  --output literature/task-bootstrap/demo-task/preflight_report.json
```

The preflight check fails if the control arm contains EGAB artifacts or if the treatment brief is not backed by a verified `policy_ir.json`. Keep `preflight_report.json` with the experiment logs so later valid-run curation can audit that the comparison was isolated before execution.

For paper-facing comparisons, use matched seeds and equal budget across control and treatment. If seeds, budget, model, evaluator, or edit surface differ, mark the result as exploratory.

Record for each run:

- run id;
- seed;
- arm: `NO_BRIEF`, `FREE_TEXT_BRIEF`, or `VERIFIED_POLICY_BRIEF`;
- model and backend;
- benchmark and metric;
- budget;
- allowed edit surface;
- mounted artifact path or hash; `agent_brief.md` / `policy_ir.json` are allowed only for `VERIFIED_POLICY_BRIEF`.

## 7. Audit Results Before Claims

After runs finish, audit route behavior and valid-run inclusion. The primary comparison is `FREE_TEXT_BRIEF` versus `VERIFIED_POLICY_BRIEF`; `NO_BRIEF` is retained for secondary context-only and total-intervention comparisons.

```bash
scripts/analyze_route_trajectory.py /path/to/control_run /path/to/treatment_run \
  --output-dir /path/to/analysis

scripts/aggregate_process_metrics.py \
  /path/to/analysis/route_trajectory_summary.json \
  --output-dir /path/to/analysis/process_metrics

scripts/curate_valid_runs.py \
  --input-csv /path/to/integrated_run_summary.csv \
  --output-dir /path/to/curation \
  --table-name main \
  --allowed-root run_root_name \
  --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF \
  --claim-tier primary_matched \
  --policy-required-arms VERIFIED_POLICY_BRIEF \
  --preflight-report literature/task-bootstrap/demo-task/preflight_report.json \
  --require-arm-artifact-contract

scripts/aggregate_endpoint_metrics.py \
  --valid-run-csv /path/to/curation/main_valid_runs.csv \
  --output-dir /path/to/analysis/endpoint_metrics \
  --horizons 10,20,50,100 \
  --score-direction min

scripts/compare_matched_arms.py \
  /path/to/analysis/endpoint_metrics/endpoint_metrics_by_arm.json \
  --control-arm FREE_TEXT_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics best_at_10,auc_at_10,best_at_20,auc_at_20,best_at_50,auc_at_50,best_at_100,auc_at_100 \
  --output-dir /path/to/analysis/endpoint_comparison

scripts/compare_matched_arms.py \
  /path/to/analysis/route_trajectory_summary.json \
  --control-arm FREE_TEXT_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics invalid_proposal_rate,repeat_failure_rate,route_entropy,time_to_best_round \
  --output-dir /path/to/analysis/process_comparison

scripts/generate_experiment_report.py \
  --protocol /path/to/experiment_protocol.json \
  --valid-run-summary /path/to/curation/valid_run_summary.json \
  --process-metrics /path/to/analysis/process_metrics/process_metrics_by_arm.json \
  --endpoint-metrics /path/to/analysis/endpoint_metrics/endpoint_metrics_by_arm.json \
  --endpoint-comparison /path/to/analysis/endpoint_comparison/matched_arm_comparison.json \
  --process-comparison /path/to/analysis/process_comparison/matched_arm_comparison.json \
  --output-dir /path/to/analysis/report
```

When `--require-arm-artifact-contract` is enabled, `curate_valid_runs.py` expects core and diagnostic arm rows to include `mounted_artifacts`, `expected_artifact_hash`, and `mounted_artifact_hash`; copy `expected_artifact_hash` and canonical `mounted_artifacts` from `arm_artifacts/artifact_hashes.csv`, then record the actual mounted hash in `mounted_artifact_hash` for each run. The curation step excludes rows where `NO_BRIEF` exposes EGAB artifacts, `FREE_TEXT_BRIEF` exposes policy artifacts, `VERIFIED_POLICY_BRIEF` lacks `agent_brief.md` or `policy_ir.json`, `IRRELEVANT_BRIEF` exposes task evidence/policy artifacts, `SEARCH_ONLY` exposes memo/policy artifacts, or the recorded artifact hash differs from the expected hash.

`aggregate_process_metrics.py` writes `process_metrics_by_arm.json`, `.csv`, and `.md`; use this arm-level table for process-control claims such as frontier adoption, invalid proposal rate, repeated failed routes, pivot latency, route entropy, and time-to-best. `aggregate_endpoint_metrics.py` writes `endpoint_metrics_by_arm.json`, `.csv`, and `.md` from curated valid runs only; use it for best@k and AUC@k endpoint tables. `compare_matched_arms.py` writes paired treatment-control deltas and bootstrap intervals for matched seeds; run it once for endpoint metrics and once for process metrics. `generate_experiment_report.py` writes a compact `experiment_report.json` and `experiment_report.md` that ties artifacts, claim boundaries, diagnostic arms, diagnostic comparisons, endpoint comparisons, process comparisons, and reproducibility checks together. Diagnostic comparisons are marked mechanism-only and must not be reported as endpoint-superiority claims. Paper-facing endpoint claims should be based on valid matched runs only. Report exclusions, failed runs, proxy review status, and whether the endpoint evidence supports the claim.
