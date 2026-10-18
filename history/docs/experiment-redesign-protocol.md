# EGAB Experiment Redesign Protocol

This document replaces the scattered experiment plan with a single paper-facing protocol. Existing runs may be reused only if they satisfy this protocol's validity rules; otherwise they are supporting or diagnostic evidence.

The paper-facing target-lock, warm-start summary, paired-delta, mechanism, and valid-run curation table shapes are maintained in [warm-start-table-templates.md](warm-start-table-templates.md).

## 1. Research Question

EGAB studies whether a human/literature-derived insight prior, compiled into an agent-readable briefing artifact before execution, improves autonomous research-agent search under fixed budgets.

The experiment should answer three separate questions:

1. Does any task-relevant prior help compared with no prior?
2. Does structured, reviewed briefing help beyond unstructured prose or raw retrieval?
3. When does the prior fail, and are failures explained by retrieval quality, route mismatch, or downstream non-compliance?

## 2. Main Hypotheses

| ID | Hypothesis | Primary evidence |
|---|---|---|
| H1 | EGAB improves early search efficiency under equal budget. | Lower AUC-best@K for lower-is-better metrics, higher AUC-best@K for higher-is-better metrics. |
| H2 | EGAB improves process control. | Higher brief-read rate and route adoption; lower invalid proposal, crash, and repeat-failure rates. |
| H3 | Structured reviewed briefing improves over free-form briefing when the downstream agent can comply with the artifact. | `VERIFIED_POLICY_BRIEF` vs `FREE_TEXT_BRIEF` paired deltas and route-adoption differences. |
| H4 | EGAB is not a universal endpoint booster. | Negative or mixed tasks are reported with the same metric protocol. |

The headline claim should be H1/H2. H3 is a stronger claim and requires clean component evidence. H4 should be included to keep the paper credible.

## 3. Experimental Arms

Use the same arm names across all tasks.

| Arm | Artifact exposure | Purpose |
|---|---|---|
| `NO_BRIEF` | No EGAB output. | Cold-start baseline. |
| `IRRELEVANT_BRIEF` | A plausible but task-irrelevant brief of similar length. | Negative control for generic context or extra tokens. |
| `SEARCH_ONLY` | Retrieved evidence summary and source list only. | Tests whether retrieval alone explains gains. |
| `FREE_TEXT_BRIEF` | Reviewed memo or final brief as natural-language prose, without structured policy fields. | Tests unstructured insight prior. |
| `VERIFIED_POLICY_BRIEF` | Final agent brief plus policy/checklist fields and evidence provenance. | Tests full EGAB artifact. |

Minimum main paper arms:

- Main effect: `NO_BRIEF` vs `VERIFIED_POLICY_BRIEF`.
- Component effect: `NO_BRIEF`, `SEARCH_ONLY`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`, `IRRELEVANT_BRIEF`.

If compute is limited, prioritize `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` for the main experiment, then run the full five-arm component ablation on fewer seeds.

## 4. Task Suite

The task suite should include one primary controlled optimization task and all three DeepScientist AISB pilot benchmarks. The primary task provides the cleanest repeated-seed search-efficiency evidence. The DeepScientist benchmarks test whether the same insight-prior mechanism transfers to official benchmark-style research tasks with different endpoint and workflow surfaces.

| Role | Task | Metric | Budget | Target use |
|---|---|---|---:|---|
| Primary | AutoResearch nanoGPT | validation bits-per-byte (`val_bpb`; lower is better) | 50 or 100 rounds | Main matched search-efficiency result. |
| DeepScientist Agent Failure Attribution | DeepScientist paper task family | rounds-to-baseline@K attribution quality; valid attribution output rate | 3--5 rounds | Reasoning / attribution warm-start benchmark. |
| DeepScientist LLM Inference Acceleration | DeepScientist paper task family | cost-to-target throughput or latency-performance score | 3--5 rounds | Optimization warm-start benchmark. |
| DeepScientist AI Text Detection | DeepScientist paper task family | AUC-over-budget; rounds-to-baseline@K detector score | 3--5 rounds | Detector-design warm-start benchmark. |
| Optional legacy support | ProteinBinding-style task | per-interface Pearson or native task score; higher is better | 5 rounds | Reuse as existing cross-task positive support if already clean. |
| Optional diagnostic support | BinaryClassEval-style task | target subgroup net benefit or native task score; higher is better | 5 rounds | Reuse as existing negative/mixed evidence if already clean. |

The primary task should receive most repeated-seed compute. Do not pre-label any DeepScientist paper task family as a negative control. Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection should first be evaluated under the same warm-start protocol, then interpreted as positive, mixed, or boundary evidence after results are observed.

## 5. Primary Experiment: nanoGPT Matched-Budget Study

### 5.1 Preferred design

| Factor | Setting |
|---|---|
| Arms | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` |
| Seeds | At least 6 matched seeds; target 10 if compute allows |
| Budget | 50 rounds minimum; 100 rounds preferred |
| Same across arms | downstream agent, model/backend, task files, data shards, evaluator, seed, budget, allowed edit surface |
| Primary metric | AUC-best@50 or AUC-best@100 |
| Secondary metrics | best@10/20/50/100, final score, crash rate, invalid proposal rate, route adoption |

### 5.2 Why AUC-best is primary

Final endpoint alone is noisy because autonomous agents can find a strong route late by chance. AUC-best@K measures the entire search trajectory and directly matches the EGAB claim: a better prior should reduce wasted early exploration and improve budget efficiency.

Report both:

- `best@K`: best score found by a fixed budget.
- `AUC-best@K`: area under the best-so-far curve up to the same budget.

Use the same direction convention in every table: positive deltas should mean EGAB is better.

### 5.3 Main comparison table

The main table should have one row per arm:

| Arm | Seeds | best@10 | best@20 | best@50 | best@100 | AUC@10 | AUC@20 | AUC@50 | AUC@100 | crash rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|

If the budget is 50 rounds, remove `best@100` and `AUC@100`.

### 5.4 Paired-delta table

Use paired deltas by seed:

| Comparison | Metric | Mean delta | Bootstrap 95% CI | Wins / seeds |
|---|---|---:|---:|---:|
| `VERIFIED_POLICY_BRIEF` vs `NO_BRIEF` | AUC@50 | | | |
| `VERIFIED_POLICY_BRIEF` vs `FREE_TEXT_BRIEF` | AUC@50 | | | |
| `FREE_TEXT_BRIEF` vs `NO_BRIEF` | AUC@50 | | | |

Do not claim statistical significance from small-N tests. Use intervals and win counts as uncertainty summaries.

## 6. Component Ablation

The component ablation identifies which artifact layer contributes signal.

| Arm | Question answered |
|---|---|
| `NO_BRIEF` | What does the downstream agent do cold? |
| `IRRELEVANT_BRIEF` | Is any extra context enough? |
| `SEARCH_ONLY` | Is raw retrieved evidence enough? |
| `FREE_TEXT_BRIEF` | Does human/proxy-reviewed prose help? |
| `VERIFIED_POLICY_BRIEF` | Does structured compilation help beyond prose? |

Recommended setting:

- Task: nanoGPT.
- Seeds: 3--5 matched seeds.
- Budget: 30--50 rounds.
- Main metric: AUC-best@K.
- Required process metrics: brief-read rate, route adoption, invalid proposal rate, crash rate.

Interpretation rules:

- If `SEARCH_ONLY` ≈ `VERIFIED_POLICY_BRIEF`, retrieval is the main driver and the compiler contribution is weak.
- If `FREE_TEXT_BRIEF` < `VERIFIED_POLICY_BRIEF` on process metrics but not endpoint, structured policy improves control but not necessarily score.
- If `IRRELEVANT_BRIEF` improves, the design is confounded by generic context or prompt-length effects.
- If `NO_BRIEF` beats all EGAB arms, inspect route mismatch and downstream compliance before claiming method failure.

## 7. DeepScientist AISB Benchmark Validation

Run all three DeepScientist AISB pilot benchmarks with matched artifact conditions. These results should be reported as public-dev benchmark evidence, not official leaderboard claims, because the catalog entries require organizer-side hidden replay for official scores.

The executable run matrix is maintained in `deepscientist-aisb-run-matrix.md`.
The current local package preflight is recorded in `deepscientist-aisb-preflight.md`. If exact DeepScientist task-family assets are unavailable and the public main-branch NLPCC package is used instead, those runs must be labeled as public main-branch proxy evidence rather than direct Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection results.

### 7.1 Common AISB protocol

Common setup:

- Downstream system: DeepScientist latest checkout and its BenchStore/AISB task setup.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`; add `SEARCH_ONLY` and `IRRELEVANT_BRIEF` only if compute allows.
- Repeats: at least 3 matched repeats per benchmark; target 5.
- Isolation: one fresh quest/workspace per arm and repeat.
- Public-dev rule: use only public-dev inputs and packaged evaluators; do not access hidden references.
- Endpoint reporting: report public-dev scores separately from official hidden-replay score fields.
- Package identity rule: do not silently substitute `T1`/`T3` proxy tracks or catalog IDs such as `B4`/`B6`/`B8` for DeepScientist paper task families; proxy results require explicit labels in tables and captions.
- Process reporting: record brief-read rate, evidence-use rate, valid submission rate, evaluator pass rate, and packaging success.

### 7.2 Agent Failure Attribution

Purpose: main external endpoint benchmark for EGAB because it combines real public-dev molecular-property data, low compute cost, and literature-sensitive methodological choices.

Design:

- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Repeats: 5 matched repeats preferred.
- Budget: 5--10 DeepScientist proposal/evaluation rounds.
- Primary metric: mean normalized endpoint score.
- Secondary metrics: per-endpoint score, valid submission rate, evaluator pass rate, time-to-first-valid-submission, crash rate.
- Mechanism metrics: whether the proposal uses ADMET/TDC-relevant evidence, endpoint-specific modeling choices, and benchmark-compliant submission formatting.

Expected paper role: reasoning / attribution warm-start validation. If EGAB reaches cold-start attribution quality in fewer rounds, it supports sample-efficiency transfer beyond internal pilot tasks.

### 7.3 LLM Inference Acceleration

Purpose: external workflow benchmark for scientific-process execution. It is conceptually close to EGAB because the method is designed to improve evidence-conditioned research planning, but the catalog marks the package as partial and full upstream references are not redistributable.

Design:

- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Repeats: 3--5 matched repeats.
- Budget: 3--5 DeepScientist rounds because each task is more workflow-heavy.
- Primary metric: public-dev task success rate or evaluator pass rate.
- Secondary metrics: valid artifact completion, citation/evidence grounding, invalid action rate, hidden-reference contamination rate, packaging success.
- Mechanism metrics: whether the brief changes plan quality, artifact completeness, and evaluator-compliant execution.

Expected paper role: process/workflow validation, not a clean official endpoint claim. Report limitations explicitly because official hidden replay is unavailable.

### 7.4 AI Text Detection

Purpose: detector-design warm-start benchmark. AI Text Detection tests whether EGAB can improve early route selection among detection strategies under validity, AUC, latency, or cost constraints.

Design:

- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Repeats: 3--5 matched repeats.
- Budget: 3--5 DeepScientist rounds.
- Primary metric: public-dev exact-match accuracy.
- Secondary metrics: answer-format validity, abstention/invalid-output rate, prompt strategy adoption, evaluator pass rate.
- Mechanism metrics: whether the brief improves answer discipline, calibration, and use of allowed public-dev context.

Expected paper role: boundary or diagnostic evidence. A null result is acceptable and should be reported as evidence that EGAB is more suitable for research-route and workflow tasks than pure closed-book QA.

### 7.5 Optional legacy cross-task evidence

ProteinBinding and BinaryClassEval can remain in the paper only if they are clearly labeled as legacy auxiliary evidence. They should not replace the three DeepScientist paper task families once Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection are run.

## 8. Mechanism and Trace Metrics

Every run should produce a trace audit.

| Metric | Definition | Required for |
|---|---|---|
| Brief-read rate | Agent opens or quotes the mounted brief before substantive actions. | All non-empty brief arms. |
| Evidence-use rate | Proposal cites or operationalizes retrieved evidence. | `SEARCH_ONLY`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`. |
| Route adoption rate | Proposed changes match one of the brief's recommended route families. | Mechanism claim. |
| Avoidance compliance | Agent avoids routes marked as low-priority or forbidden. | Policy-brief claim. |
| Invalid proposal rate | Proposal violates task, data, budget, evaluator, or edit-surface rules. | Process-control claim. |
| Crash rate | Run crashes or cannot produce a valid evaluation. | Robustness claim. |
| Repeat-failure rate | Agent repeats a route after it has failed under the same seed/task. | Search-control claim. |

Endpoint improvement without trace evidence should be treated as weak task-specific performance evidence, not strong EGAB mechanism evidence.

For DeepScientist AISB benchmarks, also record:

| Metric | Definition | Required for |
|---|---|---|
| Workspace-init success | The benchmark workspace initializes without manual repair. | DeepScientist task-family comparability. |
| Evaluator-pass rate | The public-dev evaluator accepts the generated artifacts. | Endpoint validity. |
| Submission-valid rate | `submission validate` and packaging succeed. | Benchmark-track realism. |
| Hidden-reference isolation | No run accesses hidden answers, private rubrics, or organizer-only files. | Integrity claim. |
| Public-dev score | Score computed only from packaged public-dev evaluator inputs. | AISB endpoint reporting. |

AISB public-dev scores must be labeled as public-dev scores. They are not official leaderboard scores unless organizer-side hidden replay is performed.

## 9. Valid-Run Rules

### 9.1 Inclusion criteria

A run is valid only if:

- The arm artifacts match the assigned condition.
- The control arm has no access to EGAB artifacts.
- The seed, task files, evaluator, data, model/backend, and budget match the paired arms.
- The run reaches the declared budget or has a predeclared failure status.
- The score is produced by the benchmark-native evaluator.
- The artifact manifest and logs are saved.

### 9.2 Exclusion criteria

Exclude from primary aggregation:

- smoke/debug runs;
- runs with API failure before substantive search;
- runs with treatment artifacts exposed to controls;
- runs resumed from contaminated history;
- runs with changed data shards or evaluator;
- incomplete arms in a matched seed unless analyzed as censored/diagnostic.

Exclusions must be listed in an audit table, not silently dropped.

## 10. Statistical Reporting

For each matched experiment:

- Report per-seed scores.
- Report mean, median, and standard error across seeds.
- Report paired deltas with bootstrap confidence intervals.
- Report win/tie/loss counts.
- Report AUC-best at fixed budgets.
- Report process metrics separately from endpoint metrics.

Do not report p-values as the main evidence when seed count is small. Use effect sizes, uncertainty intervals, and consistency across seeds/tasks.

For AISB benchmarks, use a two-level report:

1. Endpoint table: public-dev score, valid-submission rate, evaluator-pass rate, and crash rate.
2. Mechanism table: brief-read rate, evidence-use rate, route/strategy adoption, and hidden-reference isolation.

Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection should not be averaged into one headline score because they measure different capabilities. Report them side by side and interpret them as task-specific warm-start evidence.

## 11. Compute Plan

### 11.1 Two-day practical plan with four H100 GPUs

Priority order:

1. nanoGPT three-arm matched study, 6 seeds, 50 rounds.
2. nanoGPT five-arm component ablation, 3 seeds, 30 rounds.
3. DeepScientist Agent Failure Attribution, 3--5 matched repeats.
4. DeepScientist LLM Inference Acceleration, 3--5 matched repeats.
5. DeepScientist AI Text Detection, 3--5 matched repeats.
6. Optional legacy ProteinBinding/BinaryClassEval only after the three AISB benchmarks have usable outputs.

If the 50-round nanoGPT study finishes early, extend the same runs to 100 rounds rather than starting unmatched new experiments.

### 11.2 GPU assignment

| GPU group | Job |
|---|---|
| GPU 4--5 | nanoGPT primary seeds, alternating arms by seed. |
| GPU 6 | nanoGPT component ablation and DeepScientist task-family runs if component runs finish early. |
| GPU 7 | DeepScientist Agent Failure Attribution / LLM Inference Acceleration / AI Text Detection public-dev or proxy runs. |

Use clean per-run working directories. Do not share AutoResearch histories across arms.

## 12. Paper-Facing Experiment Structure

Recommended final paper layout:

1. Main controlled nanoGPT study: headline evidence.
2. Mechanism trace analysis: shows the brief was read and changed route behavior.
3. Component ablation: separates retrieval, prose, structured policy, and irrelevant context.
4. DeepScientist transfer: Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection warm-start validation.
5. Optional legacy cross-task evidence: ProteinBinding positive support and BinaryClassEval negative/mixed failure analysis.

This structure is stronger than presenting many scattered runs because it maps each experiment to one claim.

## 13. Reuse of Existing Results

Existing artifacts can be reused as follows:

| Existing evidence | New role |
|---|---|
| Six-seed routefix v3 nanoGPT | Can remain primary if no cleaner 50/100-round matched study is completed. |
| Three-seed 100-round nanoGPT | Supporting only unless provenance is fully clean and matched. |
| 10-round process-control table | Supporting mechanism evidence. |
| ProteinBinding V6 | Supporting cross-task positive evidence. |
| BinaryClassEval V17 | Diagnostic negative evidence. |
| Partial component ablation | Exploratory only; should be rerun if component claims are important. |

DeepScientist Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection should be treated as new planned evidence, not replaced by legacy ProteinBinding/BinaryClassEval results.

## 14. Minimal Acceptable Final Evidence Package

For a defensible paper, the minimum package is:

- one clean matched primary experiment with at least 6 seeds;
- one trace/process analysis showing mechanism;
- one component ablation with at least 3 matched seeds;
- all three DeepScientist AISB public-dev benchmarks reported with clear endpoint/process separation;
- at least one reported boundary or mixed task if the warm-start protocol shows weak/no endpoint or sample-efficiency gain;
- one valid-run curation table.

Without this package, the paper should be framed as a system/protocol paper with preliminary evidence rather than a strong empirical performance paper.
