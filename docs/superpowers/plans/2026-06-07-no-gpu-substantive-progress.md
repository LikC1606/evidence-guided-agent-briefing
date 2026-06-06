# No-GPU Substantive Progress Package Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a group-meeting-ready no-GPU progress package that produces visible artifacts, protocol checks, and proxy-smoke evidence without claiming new GPU endpoint results.

**Architecture:** The package has three layers: a T1/T3 proxy-smoke protocol, a brief/policy quality rubric, and a one-page group-meeting progress packet. It reuses existing EGAB CLI checks and current DeepScientist asset-status docs, keeps direct/proxy boundaries explicit, and writes all generated run outputs under ignored `tmp/` paths.

**Tech Stack:** Markdown docs, PowerShell commands, Python 3.12 at `C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe`, existing `egab.py` CLI, pytest, and existing document-link/release-safety checks.

---

## Scope

This plan creates a substantive no-GPU package for advisor reporting. It does not run GPU experiments, does not use old endpoint results to judge new tasks, and does not rename `T1` or `T3` as direct DeepScientist paper tasks.

The package should let the group see three concrete improvements:

1. A runnable proxy-smoke path for current local assets.
2. A quality/audit rubric for `FREE_TEXT_BRIEF` versus `VERIFIED_POLICY_BRIEF`.
3. A concise group-meeting progress packet that separates completed protocol work, current blockers, and next empirical actions.

## File Structure

- Create `docs/no-gpu-substantive-progress-package.md`: group-meeting-ready progress memo with tables for tangible progress, current blockers, and next experiments.
- Create `docs/t1-t3-proxy-smoke-protocol.md`: exact no-GPU proxy-smoke commands, outputs, inclusion rules, and reporting boundaries for `T1` and `T3`.
- Create `docs/brief-policy-quality-rubric.md`: scoring rubric for artifact quality, contamination risk, actionability, and auditability.
- Create `templates/brief_policy_quality_review/example_review.csv`: machine-readable rubric template with concrete rows.
- Modify `docs/no-gpu-paper-completion-plan.md`: link the new substantive-progress package as the next visible deliverable.
- Modify `docs/paper-assets-catalog.md`: register the proxy-smoke protocol and quality rubric as appendix/planning assets.
- Modify `docs/repository-map.md`: index the new docs and rubric template.

## Task 1: Add the Group-Meeting Progress Package

**Files:**
- Create: `docs/no-gpu-substantive-progress-package.md`
- Modify: `docs/no-gpu-paper-completion-plan.md`
- Modify: `docs/repository-map.md`

- [ ] **Step 1: Create the progress package document**

Use `apply_patch` to create `docs/no-gpu-substantive-progress-package.md` with these sections:

```markdown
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
| GPU handoff | `gpu-run-budget-sheet.md`, `deepscientist-asset-status-and-smoke-plan.md` | The run order, blocked assets, and stop rules are explicit. |
| Failure defense | `failure-result-writing-templates.md` | Mixed or negative outcomes can be reported without changing the thesis. |

## No-GPU Empirical Work To Do Next

| Work item | Output | Claim scope |
|---|---|---|
| T1 proxy smoke | Setup/evaluator/artifact smoke table | Partial public-main proxy for Agent Failure Attribution only. |
| T3 process smoke | Artifact isolation and process-readiness table | Process proxy only; not a DeepScientist paper task. |
| Brief/policy quality review | Rubric scores for free-text and verified-policy artifacts | Artifact quality and auditability, not endpoint improvement. |

## Group-Meeting Boundary

The current package supports a stronger experimental design, not a new GPU endpoint claim. Direct DeepScientist results still require the corresponding Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection assets.
```

- [ ] **Step 2: Link the progress package from the no-GPU plan**

Add one row to the core-output table in `docs/no-gpu-paper-completion-plan.md`:

```markdown
| No-GPU substantive progress package | `no-gpu-substantive-progress-package.md` | 组会可展示的 tangible progress、proxy smoke、quality rubric 和 blocker 表固定 |
```

- [ ] **Step 3: Index the progress package in the repository map**

Add one bullet under `## Core skill` in `docs/repository-map.md`:

```markdown
- `docs/no-gpu-substantive-progress-package.md`: advisor-facing no-GPU progress packet with concrete outputs, next proxy-smoke work, and claim boundaries.
```

- [ ] **Step 4: Verify Task 1 links**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_doc_links.py
```

Expected output includes:

```text
Documentation link check passed
```

- [ ] **Step 5: Commit Task 1**

Run:

```powershell
git add docs\no-gpu-substantive-progress-package.md docs\no-gpu-paper-completion-plan.md docs\repository-map.md
git commit -m "docs: add no-gpu progress package"
```

Expected result: a new commit with the progress package and links.

## Task 2: Add the T1/T3 Proxy Smoke Protocol

**Files:**
- Create: `docs/t1-t3-proxy-smoke-protocol.md`
- Modify: `docs/deepscientist-asset-status-and-smoke-plan.md`
- Modify: `docs/gpu-run-budget-sheet.md`
- Modify: `docs/paper-assets-catalog.md`

- [ ] **Step 1: Create the protocol document**

Use `apply_patch` to create `docs/t1-t3-proxy-smoke-protocol.md` with this content:

```markdown
# T1/T3 Proxy Smoke Protocol

## Purpose

This protocol produces no-GPU evidence that the EGAB warm-start package can be mounted, checked, and reported on currently runnable proxy surfaces.

It does not create direct DeepScientist endpoint claims.

## Proxy Boundaries

| Proxy | Real local track | Allowed claim |
|---|---|---|
| `T1` | `AI/CS Reasoning & Engineering` | Partial public-main reasoning/engineering proxy for Agent Failure Attribution smoke only. |
| `T3` | `Scientific Discovery` | Process and artifact-isolation proxy only. |

## Local Output Root

All smoke outputs go under ignored `tmp/`:

```text
tmp/no_gpu_proxy_smoke/
  t1/
  t3/
  artifact_contract/
  reports/
```

## Required Checks

| Check | Command | Evidence produced |
|---|---|---|
| T1 skeleton exposure | `python egab.py artifact-contract templates/deepscientist_task_skeletons/agent_failure_attribution` | Arm exposure contract for T1 proxy skeleton. |
| T3 skeleton exposure | `python egab.py artifact-contract templates/deepscientist_task_skeletons/aisb_t3_scientific_discovery_proxy` | Arm exposure contract for process proxy skeleton. |
| Documentation links | `python scripts/check_doc_links.py` | Protocol links are valid. |

## Reporting Table

| Proxy | Arm | Artifact contract | Setup smoke | Evaluator smoke | Valid submission | Claim scope |
|---|---|---|---|---|---|---|
| `T1` | `NO_BRIEF` | pending | pending | pending | pending | public-main proxy |
| `T1` | `FREE_TEXT_BRIEF` | pending | pending | pending | pending | public-main proxy |
| `T1` | `VERIFIED_POLICY_BRIEF` | pending | pending | pending | pending | public-main proxy |
| `T3` | `NO_BRIEF` | pending | pending | pending | pending | process proxy |
| `T3` | `FREE_TEXT_BRIEF` | pending | pending | pending | pending | process proxy |
| `T3` | `VERIFIED_POLICY_BRIEF` | pending | pending | pending | pending | process proxy |

## Stop Rules

- Stop if any `NO_BRIEF` arm can see EGAB artifacts.
- Stop if `FREE_TEXT_BRIEF` can see `policy_ir.json`.
- Stop if `T3` is being described as Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection.
- Stop if treatment artifacts include same-comparison baseline trajectories.
```

- [ ] **Step 2: Link protocol from the asset-status doc**

Add this sentence after the smoke-check order in `docs/deepscientist-asset-status-and-smoke-plan.md`:

```markdown
The concrete proxy-smoke protocol for `T1` and `T3` is maintained in `t1-t3-proxy-smoke-protocol.md`.
```

- [ ] **Step 3: Link protocol from the GPU budget sheet**

Add this sentence after the budget-fill table in `docs/gpu-run-budget-sheet.md`:

```markdown
For the current no-GPU proxy smoke path, use `t1-t3-proxy-smoke-protocol.md` before filling any proxy rows as complete.
```

- [ ] **Step 4: Register protocol in paper assets**

Add one appendix asset row to `docs/paper-assets-catalog.md`:

```markdown
| A11 | T1/T3 proxy smoke protocol | No-GPU proxy-smoke protocol for current local runnable surfaces; use `t1-t3-proxy-smoke-protocol.md` for claim boundaries and stop rules. |
```

- [ ] **Step 5: Verify Task 2**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' egab.py artifact-contract templates\deepscientist_task_skeletons\agent_failure_attribution
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' egab.py artifact-contract templates\deepscientist_task_skeletons\aisb_t3_scientific_discovery_proxy
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_doc_links.py
```

Expected: each artifact-contract JSON has `"status": "ok"` and the doc link check passes.

- [ ] **Step 6: Commit Task 2**

Run:

```powershell
git add docs\t1-t3-proxy-smoke-protocol.md docs\deepscientist-asset-status-and-smoke-plan.md docs\gpu-run-budget-sheet.md docs\paper-assets-catalog.md
git commit -m "docs: add t1 t3 proxy smoke protocol"
```

## Task 3: Add the Brief/Policy Quality Rubric

**Files:**
- Create: `docs/brief-policy-quality-rubric.md`
- Create: `templates/brief_policy_quality_review/example_review.csv`
- Modify: `docs/no-gpu-substantive-progress-package.md`
- Modify: `docs/paper-assets-catalog.md`
- Modify: `docs/repository-map.md`

- [ ] **Step 1: Create the rubric doc**

Use `apply_patch` to create `docs/brief-policy-quality-rubric.md`:

```markdown
# Brief/Policy Quality Rubric

## Purpose

This rubric evaluates EGAB artifacts before downstream GPU execution. It supports auditability and prior-quality claims, not endpoint superiority.

## Scoring Scale

| Score | Meaning |
|---:|---|
| 0 | Missing or harmful. |
| 1 | Present but generic, weak, or hard to audit. |
| 2 | Specific, evidence-linked, and actionable. |

## Criteria

| Criterion | What to score | Failure signal |
|---|---|---|
| Evidence grounding | Claims cite retained public evidence or task-visible context. | Recommendations appear unsupported. |
| Metric awareness | Brief names the task metric, direction, and validity constraints. | Agent could optimize the wrong target. |
| Route specificity | Suggested actions are concrete enough for a downstream agent to try. | Brief only says "improve performance". |
| Avoid-list usefulness | Known invalid routes or risky changes are explicit. | Agent may waste rounds on forbidden or invalid edits. |
| Pivot rule clarity | The artifact says when to abandon a route. | Agent can keep repeating a failed strategy. |
| Contamination risk | Artifact avoids hidden labels, baseline trajectories, and treatment outcomes. | Same-comparison results leak into treatment. |
| Policy auditability | `policy_ir.json` exposes route, evidence, constraints, and abstention fields. | Structured arm is only prose in JSON shape. |

## Reporting

Report mean score by artifact and criterion. If `VERIFIED_POLICY_BRIEF` scores lower than `FREE_TEXT_BRIEF`, write it as a prior-representation boundary rather than an endpoint failure.
```

- [ ] **Step 2: Create the CSV review template**

Use `apply_patch` to create `templates/brief_policy_quality_review/example_review.csv`:

```csv
task_family,asset_label,proxy_track,arm,criterion,score,reviewer_type,evidence_note
Agent Failure Attribution,public-main proxy,T1,FREE_TEXT_BRIEF,evidence_grounding,1,proxy_review,Uses task-visible proxy framing but needs task-specific evidence IDs.
Agent Failure Attribution,public-main proxy,T1,FREE_TEXT_BRIEF,metric_awareness,1,proxy_review,Names reasoning/engineering proxy but must lock metric direction before execution.
Agent Failure Attribution,public-main proxy,T1,VERIFIED_POLICY_BRIEF,policy_auditability,2,proxy_review,Policy fields expose route and constraint structure for audit.
AISB/NLPCC Scientific Discovery proxy,process proxy,T3,VERIFIED_POLICY_BRIEF,contamination_risk,2,proxy_review,Process proxy must not be renamed as a paper task family.
```

- [ ] **Step 3: Link rubric from the progress package**

Add this row to the `No-GPU Empirical Work To Do Next` table in `docs/no-gpu-substantive-progress-package.md`:

```markdown
| Brief/policy quality rubric | Rubric scores for free-text and verified-policy artifacts | Prior quality and auditability only; no endpoint claim. |
```

- [ ] **Step 4: Register rubric in paper assets and repository map**

Add one appendix row to `docs/paper-assets-catalog.md`:

```markdown
| A12 | Brief/policy quality rubric | No-GPU artifact-quality scoring surface; use `brief-policy-quality-rubric.md` to support prior auditability claims. |
```

Add two bullets to `docs/repository-map.md`:

```markdown
- `docs/brief-policy-quality-rubric.md`: no-GPU rubric for judging EGAB brief and policy artifact quality before endpoint runs.
- `templates/brief_policy_quality_review/`: CSV template for brief/policy quality reviews.
```

- [ ] **Step 5: Verify Task 3**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_doc_links.py
git diff --check
```

Expected: doc links pass and `git diff --check` exits 0.

- [ ] **Step 6: Commit Task 3**

Run:

```powershell
git add docs\brief-policy-quality-rubric.md templates\brief_policy_quality_review\example_review.csv docs\no-gpu-substantive-progress-package.md docs\paper-assets-catalog.md docs\repository-map.md
git commit -m "docs: add brief policy quality rubric"
```

## Task 4: Record No-GPU Verification Evidence

**Files:**
- Modify: `docs/no-gpu-substantive-progress-package.md`
- Modify: `docs/t1-t3-proxy-smoke-protocol.md`

- [ ] **Step 1: Run current no-GPU checks**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_doc_links.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_repository_manifest.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_release_safety.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_doc_links.py tests\test_repository_manifest.py tests\test_release_safety.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' egab.py artifact-contract templates\deepscientist_task_skeletons\agent_failure_attribution
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' egab.py artifact-contract templates\deepscientist_task_skeletons\aisb_t3_scientific_discovery_proxy
```

Expected:

- doc links pass;
- repository manifest passes;
- release safety passes;
- 7 pytest tests pass;
- both artifact-contract commands return `"status": "ok"`.

- [ ] **Step 2: Add a verification table to the progress package**

Append this table to `docs/no-gpu-substantive-progress-package.md`, replacing the date only if the local date is different when the task is executed:

```markdown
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
```

- [ ] **Step 3: Mark the protocol reporting table as readiness-only**

In `docs/t1-t3-proxy-smoke-protocol.md`, add this sentence below the reporting table:

```markdown
Rows in this table are readiness and compliance evidence until an actual downstream proxy run writes evaluator outputs and valid-run curation.
```

- [ ] **Step 4: Commit Task 4**

Run:

```powershell
git add docs\no-gpu-substantive-progress-package.md docs\t1-t3-proxy-smoke-protocol.md
git commit -m "docs: record no-gpu verification evidence"
```

## Task 5: Final Verification and Push

**Files:**
- No new files.

- [ ] **Step 1: Run final verification**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_doc_links.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_repository_manifest.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_release_safety.py
git diff --check
git status --short --branch
```

Expected:

- link check passes;
- repository manifest passes;
- release safety passes;
- `git diff --check` exits 0;
- branch is ahead of `origin/main` only by the new commits before pushing.

- [ ] **Step 2: Push**

Run:

```powershell
git push origin main
git status --short --branch
```

Expected after push:

```text
## main...origin/main
```

## Self-Review Notes

- Spec coverage: The plan covers the requested no-GPU substantive progress through proxy smoke, artifact quality scoring, and group-meeting reporting.
- Placeholder scan: The plan contains explicit paths, commands, and output locations.
- Scope check: This is a documentation and no-GPU verification package. It does not include GPU execution or direct DeepScientist endpoint claims.
