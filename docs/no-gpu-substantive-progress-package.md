# No-GPU Substantive Progress Package

## Purpose

This package translates the current no-GPU work into advisor-facing progress. It separates protocol progress from empirical endpoint results, and it names the next no-GPU actions that can produce visible evidence before GPU access is available.

## One-Sentence Update

EGAB has moved from an informal prior idea to a controlled, artifact-isolated warm-start evaluation package; without GPU, the next substantive step is to validate the package through T1/T3 proxy smoke checks and brief/policy quality scoring.

## Tangible Progress

| Area | Concrete output | Why it matters |
|---|---|---|
| Claim boundary | `paper-story-lock.md`, `paper-claim-ledger.md` | The paper no longer depends on universal endpoint superiority. |
| Task identity | `deepscientist-task-family-mapping.md` | The paper uses real task-family names and keeps `T1/T3` as proxy labels. |
| Artifact isolation | `artifact-isolation-contract.md`, `artifact-contract` CLI | The treatment can be audited as a pre-run prior instead of hidden prompt tuning. |
| Proxy readiness | `no-gpu-proxy-readiness-report.md` | T1/T3 proxy skeletons pass arm exposure checks while brief-quality correctly rejects placeholders. |
| GPU handoff | `gpu-run-budget-sheet.md`, `deepscientist-asset-status-and-smoke-plan.md` | The run order, blocked assets, and stop rules are explicit. |
| Failure defense | `failure-result-writing-templates.md` | Mixed or negative outcomes can be reported without changing the thesis. |

## No-GPU Empirical Work To Do Next

| Work item | Output | Claim scope |
|---|---|---|
| T1 proxy smoke | Setup/evaluator/artifact smoke table | Partial public-main proxy for Agent Failure Attribution only. |
| T3 process smoke | Artifact isolation and process-readiness table | Process proxy only; not a DeepScientist paper task. |
| Brief/policy quality rubric | Rubric scores for free-text and verified-policy artifacts | Prior quality and auditability only; no endpoint claim. |
| Proxy readiness repair | Replace placeholder T1/T3 artifacts and rerun `egab brief-quality` | Artifact readiness only; still proxy/process scoped. |

## Group-Meeting Boundary

The current package supports a stronger experimental design, not a new GPU endpoint claim. Direct DeepScientist results still require the corresponding Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection assets.

## Verification Evidence

| Check | Status | Scope |
|---|---|---|
| Documentation links | passed | All committed Markdown links. |
| Repository manifest | passed | Required repo entrypoints and docs. |
| Release safety | passed | Secret/path safety scanner. |
| Related pytest subset | passed | Doc links, repository manifest, release safety tests. |
| T1 proxy skeleton artifact contract | passed | `agent_failure_attribution` skeleton exposure boundary. |
| T3 process proxy skeleton artifact contract | passed | `aisb_t3_scientific_discovery_proxy` skeleton exposure boundary. |

These checks are no-GPU readiness evidence. They are not endpoint results.
