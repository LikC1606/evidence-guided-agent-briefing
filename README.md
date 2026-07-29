# Evidence-Guided Agent Briefing

Evidence-Guided Agent Briefing（EGAB）is a pre-execution layer for studying and compiling explicit priors for autonomous research agents.

For a first-time task, EGAB retrieves and downloads task-local sources, audits their provenance, and compiles a frozen predictive prior over nonexclusive task mechanisms:

- `evidence.json` and `sources/`: the retained local evidence snapshot and downloaded source material.
- `reference_class_cases.frozen.json`: explicit true/false cases bound to exact source evidence.
- `predictive_prior.compiler.json`: deterministic Beta-Binomial posteriors and robustness checks.
- `prior_curation_audit.json`: controller-only checks for atomicity, scope, actionability, independent-source traceability, and compactness.
- arm-isolated `task_start_prior.json` mounts: four matched inputs plus optional diagnostic `PERMUTED_PRIOR`.

The historical V1-V4 policy path also produces:

- `agent_brief.md`: concise execution guidance for the downstream agent.
- `policy_ir.json`: machine-checkable route policy with evidence IDs, risks, pivot rules, and claim boundaries.
- `decision_trace.json`: shared, auditable decision structure emitted by every counted v2 arm.
- arm-isolated mounts: matched `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` experiment inputs.

## Why It Exists

Recent AI-scientist systems can propose hypotheses, edit code, execute experiments, analyze feedback, and iterate. Although their implementations differ, they share the structure of budget-constrained sequential search over research actions: an initial state is selected, scientific knowledge and observed results are incorporated, and subsequent actions are chosen under limited compute, time, or API budgets.

This makes the initial state of the search scientifically important. Existing systems often use literature, memory, feedback, or human goals inside a larger agent loop, but they rarely isolate a researcher- or literature-derived insight as a controlled pre-run prior.

EGAB therefore studies a narrower question:

> Can human/literature insight be injected as an explicit, auditable prior before autonomous research search begins?

EGAB is not another full AI scientist. Its paper mainline is a task-local evidence layer for testing whether a source-grounded starting distribution improves early route choice and finite-budget search. Retrieval and source acquisition happen only to build the frozen first-task package. DeepScientist or AutoResearch remains responsible for all later adaptation.

## Quick Start

```bash
python -m pip install -e .
egab doctor
egab self-test
egab pipeline-gate examples/minimal/task --overwrite
```

For the full collaborator workflow, see `docs/quickstart.md`.

## Task-Local Mainline

```text
validated task contract -> task-specific queries -> source search and download
-> quote/hash/leakage audit -> explicit independent reference cases
-> Beta-Binomial mechanism probabilities + leave-one-source-out robustness
-> frozen local evidence store + four isolated experiment arms
-> open-space DeepScientist and AutoResearch execution
```

The paper mainline is V13. It estimates mechanism probabilities from a frozen external reference class with a `Beta(1,1)` prior. Every counted case must be independent, explicitly true or false in the source, and bound to an exact evidence locator; missing mentions are unknown, not false. The downstream agent receives probabilities and falsifiable observable predictions, never an algorithm recommendation, sampled state, candidate set, reranking decision, or online update. Downloaded papers, repositories, and documentation remain in a hashed local database, and each informative factor exposes at most one compact evidence excerpt.

| Arm | Input | Purpose |
|---|---|---|
| `NATIVE` | no task-prior artifacts | cold-start native-agent baseline |
| `EVIDENCE_ONLY` | frozen evidence and identical downloaded sources | controls for extra information |
| `UNIFORM_PRIOR` | the same evidence and factor text with zero log odds | controls for factor vocabulary and prior format |
| `LITERATURE_PRIOR` | the same evidence and factors with source-robust probabilities | tests the informative task-start prior |
| `PERMUTED_PRIOR` | the same probability multiset assigned to different factors, when identifiable | diagnostic test of factor-probability matching |

The primary endpoint is paired raw first-round hidden normalized improvement. Three-round best-so-far AUC, the benchmark endpoint, time/tokens to target, invalid-run rate, and prior-use traces are secondary. Fallback scores cannot replace the raw candidate as the primary metric.

Post-run `egab.prior_utilization.v1` summaries report prior read/use/rejection rates, success conditional on prior use, factor coverage, and factors used per proposal. They never feed outcomes back into the frozen prior.

Treatment arms are unavailable unless there is at least one factor with five independent explicit cases, posterior mean at least `0.1` from `0.5`, direction-stable leave-one-source-out estimates, distinct falsifiable true/false predictions, and a treatment-blind Native headroom pass. `PERMUTED_PRIOR` additionally requires at least two factors and probability spread of at least `0.15`.

```bash
python egab.py task-prior --help
python egab.py task-prior-v9 --help
python egab.py task-prior-v12 --help
python egab.py prior-admission-v12 --help
python egab.py prior-finalize-v12 --help
python egab.py predictive-prior-v13 --help
python egab.py task-prior-freeze --help
```

Use the locked V13 finalizer for new paper experiments after the evidence package, reference cases, and treatment-blind headroom audit are frozen:

```bash
python egab.py predictive-prior-v13 \
  --package path/to/frozen_evidence_package \
  --reference-cases path/to/reference_class_cases.json \
  --headroom-audit path/to/predictive_prior_headroom.json \
  --output path/to/v13_task
```

The finalizer validates evidence bindings, compiles exact posterior summaries, records rejection when admission fails, and otherwise creates isolated V13 arms. `task-prior-v12`, `prior-admission-v12`, `prior-finalize-v12`, V9, and the generic prior modes remain historical reproduction surfaces.

## Historical Policy Workflow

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

### Decision Protocol v2

`egab.policy_ir.v1` remains the default compiler output and is never upgraded in place. Explicit v2 compilation adds an evidence-grounded decision protocol and a shared `egab.decision_trace.v1` output contract:

```bash
python scripts/compile_reviewed_memo_to_brief.py <task_root> --policy-version v2 --overwrite
egab decision-audit --trace decision_trace.json --run-contract run_contract.json --policy-ir policy_ir.json
```

Trace compliance is deterministic audit evidence. Missing or noncompliant traces do not rewrite a strategy, trigger a retry, or suppress valid endpoint scoring. Compliance is a mechanism metric and cannot substitute for endpoint improvement.

### Action Binding v3

Opt-in v3 task packages use `egab.decision_trace.v2` and keep two identities separate. A policy route ID records the evidence-backed route declared by the agent. A submitted action ID is a canonical SHA-256 fingerprint of the concrete task action extracted by a task adapter. The runner recomputes action IDs from frozen output and audits them independently from endpoint scoring.

Action binding proves trace-to-submission consistency. It does not prove that a submitted action is scientifically consistent with the prose meaning of a policy route. Legacy v1/v2 packages remain on their existing trace path, and v3 never repairs a trace, retries a cell, or suppresses metrics for a separately valid submission.

## External Symbolic Policy Experiment

The frozen external-symbolic experiment tests whether a verified route policy improves four-round symbolic discovery. The primary contrast is `VERIFIED_POLICY_BRIEF` versus evidence-matched `FREE_TEXT_BRIEF`; `VERIFIED_POLICY_BRIEF` versus `NO_BRIEF` is a supporting total-effect comparison. Policy artifacts and task hashes are frozen before any downstream endpoint run.

Experiment control uses GPT-5.6 with `reasoning_effort=xhigh` for protocol decisions, preparation, auditing, analysis, and claim adjudication. Both DeepScientist and AutoResearch execution arms use GPT-5.4. Historical native-command or passthrough runs are not counted as real DeepScientist evidence.

```bash
egab symbolic-prepare --help
egab symbolic-run --help
egab symbolic-audit --help
egab symbolic-analyze --help
egab model-contract --help
```

The registered workflow provides smoke, pilot, and paper matrix contracts, but registration alone is not evidence of an endpoint benefit. Paper-facing claims require complete paired trajectories, a clean leakage audit, and the preregistered AUC4 promotion gate.

## What EGAB Checks

- retrieval quality and task relevance;
- memo-to-brief evidence grounding;
- `policy_ir.json` schema and route taxonomy;
- arm isolation and artifact hashes;
- valid-run curation before endpoint aggregation;
- separation between process evidence and endpoint evidence.
- decision-trace validity and policy compliance without automatic repair.
- action-binding consistency between traces and frozen submissions.
- route-to-action compatibility from adapter-owned public tags, audited independently from endpoint scoring.

## Executable Route Boundary

Policy IR v3 separates decision controls from executable routes: controls are not selectable routes, and only route entries with `action_constraints` may be selected. The generic checker treats action tags as adapter-owned opaque strings; task vocabulary belongs in the adapter, not in EGAB core.

Route-action compatibility is a process metric and cannot replace endpoint evidence. A high compatibility rate with no positive AUC effect falsifies the proposed mechanism rather than supporting a successful treatment claim.

[AgentSpec](https://arxiv.org/abs/2503.18666), [VIGIL](https://arxiv.org/abs/2606.26524), and [ContextCov](https://arxiv.org/abs/2603.00822) are direct executable-rule precedents. EGAB's scoped contribution is evidence-provenanced scientific route control plus matched-arm evaluation, not runtime enforcement in general.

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
- SkillOS-informed prior curation: `docs/superpowers/specs/2026-07-27-egab-prior-curation.md`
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
