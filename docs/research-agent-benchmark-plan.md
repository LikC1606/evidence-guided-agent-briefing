# Research-Agent Benchmark Plan for EGAB

> Status (2026-07-18): the immediate MLAgentBench-first recommendation in this
> document is superseded by the broader, runtime-gated shortlist in
> [`benchmark-expansion-20260718.md`](benchmark-expansion-20260718.md). This
> document remains the general external-benchmark design reference.

This document defines a more complete evaluation plan for EGAB as an evidence-guided pre-execution control layer for autonomous research agents.

## 1. Evaluation Problem

The current weak point is not the project idea. The weak point is that endpoint results from custom AutoResearch-style experiments are noisy and do not yet provide a universally convincing effectiveness metric.

Therefore EGAB should be evaluated on two separated surfaces:

1. **Benchmark-native endpoint performance**: the official score, rank, pass rate, or task reward of an external benchmark.
2. **EGAB mechanism performance**: whether the evidence-to-policy artifacts improve route discipline, auditability, invalid-proposal control, and search efficiency.

These two surfaces must not be merged into a single workflow score.

## 2. Claim Boundary

- Evidence surface: endpoint metrics and process metrics are both needed; process metrics are the primary mechanism evidence.
- Comparability verdict: endpoint claims require matched seeds, equal budgets, same downstream agent, same model/backend, same task split, and clean artifact isolation.
- Supported claim: EGAB can be claimed to improve evidence-grounded workflow control if process metrics improve under matched arms.
- Unsupported claim: EGAB cannot be claimed to universally improve downstream task scores unless external benchmark endpoints improve across matched tasks and seeds.
- Escalation path: run a small external benchmark suite with `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`, then report endpoint and mechanism metrics separately.

## 3. Benchmark Candidates

| Benchmark | What it evaluates | Endpoint metric | Fit for EGAB | Cost/risk | Recommendation |
|---|---|---:|---|---|---|
| MLE-bench | Agents solving Kaggle-style ML engineering tasks | competition score, medal/rank thresholds, best submission | High: objective endpoint, strong relevance to autonomous ML research | Expensive; many tasks require GPU/data setup | Use as the main external benchmark if compute allows |
| MLAgentBench | LLM agents performing ML experimentation tasks | task-specific validation/test metric | High: close to current AutoResearch/nanoGPT setup and easier to instrument | Smaller/older task set; endpoint may saturate | Use as first feasibility benchmark |
| MLGym / MLGym-Bench | Open-ended ML tasks in Gym-like environments | benchmark-native task reward/score | High: good for route trajectories and agent-policy evaluation | Setup overhead; need inspect task compatibility | Use after MLAgentBench if environment setup is stable |
| AIRS-Bench | Full-spectrum AI research lifecycle tasks | research-task performance over SOTA-style tasks | Very high concept fit | Heavy; likely not a 2-day experiment | Keep as ambitious follow-up |
| PaperBench | Reproducing ML research papers | rubric-based reproduction score | Good for research-agent claims | Expensive; grading/rubric complexity | Use as later high-impact experiment |
| ScienceAgentBench | Data-driven scientific discovery tasks | code/output correctness over scientific tasks | Good secondary benchmark beyond nanoGPT/ML | May test coding more than route-policy use | Use as non-LM generalization benchmark |
| BLADE / DiscoveryBench | Data-analysis and discovery workflows | task-specific discovery correctness | Medium: useful for data-science route planning | Less aligned with ML model optimization | Use as diagnostic, not primary |
| AutoResearchBench / DeepResearch-style benchmarks | Literature discovery and research question answering | retrieval/answer quality | High for EGAB retrieval module only | Does not test downstream optimizer strongly | Use as retrieval-quality diagnostic |
| LAB-Bench / LAB-Bench2 | Scientific knowledge and lab reasoning | answer accuracy / task success | Low-to-medium for EGAB | More QA than autonomous experimentation | Not primary |
| CORE-Bench / reproduction benchmarks | Computational reproducibility | reproduction success | Good for auditability and artifact discipline | Heavy environment setup | Later follow-up |

Source anchors:

- MLE-bench: https://github.com/openai/mle-bench
- MLAgentBench: https://github.com/snap-stanford/MLAgentBench
- MLGym: https://github.com/facebookresearch/MLGym
- PaperBench: https://github.com/openai/paperbench
- ScienceAgentBench: https://github.com/OSU-NLP-Group/ScienceAgentBench
- BLADE: https://github.com/behavioral-data/BLADE
- DiscoveryBench: https://github.com/allenai/discoverybench

## 4. Recommended Benchmark Stack

Generate the machine-readable suite scaffold with:

```bash
egab benchmarks --output-dir artifacts/research-agent-benchmarks
egab benchmark-matrix --benchmark MLAgentBench --task "<task>" --seed 11 --seed 13 --budget "100 rounds" --output-dir artifacts/mlagentbench-matrix --overwrite
egab benchmark-mounts --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json --task-root <task_root> --output-dir artifacts/mlagentbench-mounts --overwrite
egab patch-mlagentbench --repo-root /path/to/MLAgentBench
egab benchmark-launch --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json --preset mlagentbench --repo-root /path/to/MLAgentBench --output-dir artifacts/mlagentbench-launch --overwrite
egab mlagentbench-trace-audit --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json --output-dir artifacts/mlagentbench-trace-audit --overwrite
```

### Tier 1: Immediate External Benchmark

Use **MLAgentBench first** if the priority is to get reliable results within days.

Reason:

- It is closer to the current AutoResearch/nanoGPT workflow.
- It exposes task-level endpoint scores.
- It should be easier to wrap with EGAB arms.
- It is suitable for measuring route adoption, invalid proposals, and time-to-best.
- Before launching, run `egab patch-mlagentbench --repo-root /path/to/MLAgentBench --check-only`; if it fails, run the same command without `--check-only` and re-check.
- After runs finish, run `egab mlagentbench-trace-audit` to verify brief-read compliance and NO_BRIEF isolation before interpreting endpoint scores.

### Tier 2: Stronger Objective Endpoint

Use **MLE-bench** as the main paper-facing benchmark if setup succeeds.

Reason:

- It has objective competition-style metrics.
- It is harder for reviewers to dismiss as a custom toy task.
- It evaluates the kind of iterative ML engineering where EGAB should help.

### Tier 3: Generalization

Use **ScienceAgentBench** or a small **DiscoveryBench/BLADE** subset to show EGAB is not only a nanoGPT or Kaggle-helper.

Reason:

- It tests whether the evidence-to-policy compiler can adapt route guidance to non-LM scientific tasks.
- It supports a stronger “research-agent control layer” story.

## 5. Experimental Arms

Use the same arms across all external benchmarks.

| Arm | Mounted information | Purpose |
|---|---|---|
| `NO_BRIEF` | No EGAB artifacts | Baseline autonomous agent |
| `FREE_TEXT_BRIEF` | Prose evidence summary only | Controls for “more text / more context” |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` + `policy_ir.json` + verified mount manifest | Tests EGAB structure, policy, and auditability |
| `SEARCH_ONLY` | Raw or lightly summarized search evidence | Separates retrieval value from memo/brief compilation |
| `IRRELEVANT_BRIEF` | Task-irrelevant but plausible brief | Negative control against generic briefing effects |

Minimum paper-facing comparison:

```text
NO_BRIEF vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF
```

Diagnostic comparison if budget permits:

```text
SEARCH_ONLY vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF
IRRELEVANT_BRIEF vs VERIFIED_POLICY_BRIEF
```

## 6. Endpoint Metrics

Each benchmark keeps its native score as the endpoint metric.

| Benchmark | Primary endpoint | Secondary endpoint |
|---|---|---|
| MLE-bench | official competition score normalized by task; medal/rank if available | best@budget, time-to-best, cost-to-best |
| MLAgentBench | task-specific validation/test metric | best@round, AUC-over-rounds |
| MLGym | environment reward or benchmark score | steps-to-best, invalid-action rate |
| ScienceAgentBench | pass/correctness score | execution success rate, error rate |
| BLADE/DiscoveryBench | task-specific discovery correctness | valid-analysis rate, evidence use |

For iterative agents, always report:

- `best@10`, `best@20`, `best@50`, `best@100` when round logs exist;
- `AUC@10`, `AUC@20`, `AUC@50`, `AUC@100`;
- `time-to-best`;
- `cost-to-best`;
- number of valid submissions/proposals.

## 7. EGAB Mechanism Metrics

These metrics are the main way to explain why endpoint results improve or fail.

| Metric | Definition | Expected EGAB effect |
|---|---|---|
| Route adoption rate | Fraction of proposals matching a policy route family | Higher for `VERIFIED_POLICY_BRIEF` |
| First-route adoption | Whether the first valid attempt follows the top-ranked route | Higher |
| Invalid proposal rate | Fraction of attempts violating task/evaluator/data constraints | Lower |
| Repeat failed-route rate | Fraction of proposals repeating a known failed route without pivot | Lower |
| Pivot latency | Rounds needed to leave a failing route after evidence of failure | Lower |
| Evidence citation compliance | Decisions linked to evidence IDs or explicit abstention | Higher |
| Claim-boundary violation rate | Summaries or proposals making unsupported claims | Lower |
| Artifact contamination rate | Forbidden EGAB artifacts visible in control arms | Zero |
| Time-to-valid-candidate | Wall time/rounds until first valid candidate | Lower |
| Cost-to-best | API/GPU cost until best score | Lower if briefing improves search efficiency |

## 8. Validity Controls

Each run must satisfy these controls before entering the main table:

- Same downstream agent and launcher.
- Same model, base URL, reasoning effort, and API configuration.
- Same seed set and equal round/time/token/GPU budget.
- Same task data split and evaluator.
- Separate clean workspace per arm and seed.
- No historical run artifacts mounted into the agent context.
- `NO_BRIEF` has no `agent_brief.md`, `policy_ir.json`, memo, retrieval logs, or EGAB artifact paths.
- `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` share the same evidence fingerprint.
- `VERIFIED_POLICY_BRIEF` passes policy/brief consistency verification before execution.
- API failures, 429/503 events, GPU preemption, and interrupted rounds are logged and either repaired from the failure point or excluded with reason.

## 9. Statistical Reporting

For each benchmark:

1. Report per-task and per-seed scores.
2. Use paired deltas: `VERIFIED_POLICY_BRIEF - NO_BRIEF` and `VERIFIED_POLICY_BRIEF - FREE_TEXT_BRIEF`.
3. Report mean, median, bootstrap confidence interval if sample size permits.
4. Report win/tie/loss counts.
5. Report both endpoint and process metrics.
6. Do not claim significance with tiny seed counts; use estimation language.

Recommended minimum:

- 3 tasks × 3 seeds × 3 arms for one external benchmark.
- 1 secondary benchmark with 2-3 small tasks × 3 arms if time permits.
- Existing AutoResearch experiments should be labeled as exploratory/internal unless fully matched and clean.

## 10. Two-Day Execution Plan

### Day 1: External benchmark feasibility

1. Clone/install MLAgentBench and run one baseline task manually.
2. Add an EGAB wrapper that creates arm-specific clean workspaces.
3. Run a smoke test:
   - one task;
   - one seed;
   - `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`;
   - small budget.
4. Verify:
   - endpoint score extraction;
   - route log extraction;
   - artifact isolation;
   - policy verifier pass.

### Day 2: Small matched suite

1. Select 3 tasks that finish reliably.
2. Run 3 seeds per task and arm.
3. Aggregate:
   - benchmark-native endpoint;
   - EGAB process metrics;
   - valid-run curation.
4. Produce:
   - endpoint table;
   - mechanism table;
   - route trajectory plot;
   - failure analysis table.

If MLE-bench setup is stable, replace MLAgentBench with a small MLE-bench subset. If not, keep MLAgentBench as the immediate benchmark and present MLE-bench as the next stronger target.

## 11. Paper-Facing Table Design

### Table 1: External benchmark endpoint

Columns:

- benchmark;
- task;
- seed;
- arm;
- native score;
- normalized score;
- best@budget;
- time-to-best;
- cost-to-best;
- valid proposals.

### Table 2: Mechanism metrics

Columns:

- benchmark;
- task;
- arm;
- route adoption;
- first-route adoption;
- invalid proposal rate;
- repeat failed-route rate;
- pivot latency;
- evidence citation compliance;
- artifact contamination.

### Table 3: Paired deltas

Columns:

- benchmark;
- task;
- seed;
- `VERIFIED_POLICY_BRIEF - NO_BRIEF`;
- `VERIFIED_POLICY_BRIEF - FREE_TEXT_BRIEF`;
- endpoint win/tie/loss;
- process win/tie/loss.

### Figure 1: Endpoint-over-budget curves

Plot:

- x-axis: round/time/token budget;
- y-axis: benchmark-native normalized score;
- curves: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`;
- shaded region: seed variability.

### Figure 2: Mechanism dashboard

Plot:

- route adoption;
- invalid proposal rate;
- repeat failed-route rate;
- time-to-valid-candidate.

This figure should support the mechanism claim even when endpoint gains are mixed.

## 12. Decision Rules

Proceed with strong endpoint claims only if:

- `VERIFIED_POLICY_BRIEF` beats both `NO_BRIEF` and `FREE_TEXT_BRIEF` on endpoint mean or paired win rate;
- process metrics improve in the predicted direction;
- no artifact contamination exists;
- results are matched by seed and budget.

Proceed with process-control claims if:

- endpoint is mixed or tied;
- process metrics improve clearly;
- the agent actually reads or follows the brief;
- invalid proposal and repeated-route failures decrease.

Downgrade or pause if:

- `FREE_TEXT_BRIEF` matches `VERIFIED_POLICY_BRIEF`;
- `IRRELEVANT_BRIEF` matches task-relevant EGAB;
- route adoption does not change;
- retrieval evidence is generic or unrelated;
- the downstream agent ignores the mounted brief.

## 13. Practical Recommendation

The next experiment should not be another custom-only AutoResearch run.

Use the current AutoResearch/nanoGPT experiments as internal motivation, then add:

1. **MLAgentBench matched-arm pilot** as the immediate external benchmark.
2. **MLE-bench small subset** as the stronger objective endpoint target.
3. **ScienceAgentBench or DiscoveryBench diagnostic subset** as generalization.

This gives EGAB a defensible evaluation stack:

```text
Internal motivation -> external ML-agent benchmark -> non-LM scientific generalization -> mechanism audit
```

That stack directly addresses the current problem: strong idea, noisy endpoint results, and lack of a standard metric.
