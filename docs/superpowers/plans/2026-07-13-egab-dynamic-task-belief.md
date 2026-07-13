# EGAB Dynamic Task-Belief Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace finite route probabilities with source-grounded task-mechanism beliefs that are conservatively initialized, updated only by attributable experiments, and exposed to DeepScientist and AutoResearch without restricting their open action spaces.

**Architecture:** Preserve all legacy prior modes and add an independent `dynamic-task-belief` pipeline. A two-pass downstream round first generates native hypotheses, then consumes a bounded treatment packet, freezes attribution before evaluation, and deterministically updates only the primary claim after valid public metrics.

**Tech Stack:** Python 3.12 standard library, JSON Schema draft 2020-12, pytest, existing EGAB acquisition and hash helpers, local Codex CLI, DeepScientist CLI, AutoResearch workspaces, and the existing remote evaluator controller.

---

## File Map

- `scripts/task_belief_contracts.py`: contract constants, canonical hashes, and validators.
- `scripts/compile_task_beliefs.py`: evidence-to-claim compilation and initial applicability math.
- `scripts/audit_task_belief_claims.py`: source-locator grounding and atomicity audit.
- `scripts/update_task_beliefs.py`: metric normalization, generalized-Bayesian update, and hash chain.
- `scripts/build_task_belief_packet.py`: deterministic bounded packet selection.
- `scripts/generate_task_belief_arms.py`: four matched treatment bundles.
- `scripts/run_task_belief_agent_round.py`: native-first and treatment-aware local Codex stages.
- `scripts/run_task_belief_attribution_audit.py`: metric-blind control-model audit.
- `scripts/run_task_belief_campaign.py`: resume-safe evaluator and update controller.
- `scripts/analyze_task_belief_experiment.py`: mechanism and downstream summaries.
- Four JSON schemas under `schemas/` for claims, state/packet, and experiment records.

Modify `scripts/prior_compiler_prompts.py`, `scripts/run_task_prior_pipeline.py`, and `scripts/freeze_task_prior.py` only at their established mode/freeze boundaries. Keep legacy route-prior fixtures byte-compatible.

Execute this plan in a new worktree rooted at commit `4d7e77d`. Leave the current worktree's uncommitted old-runner files untouched.

## Contract Versions

```text
egab.task_belief_claims.v1
egab.task_belief_state.v1
egab.task_belief_packet.v1
egab.hypothesis_registration.v1
egab.belief_observation.v1
egab.belief_update.v1
egab.task_belief_arm.v1
egab.task_belief_campaign.v1
egab.task_belief_analysis.v1
```

### Task 1: Isolated Worktree And Contracts

**Files:**
- Create: `scripts/task_belief_contracts.py`
- Create: `schemas/task_belief_claims.schema.json`
- Create: `schemas/task_belief_state.schema.json`
- Create: `schemas/task_belief_packet.schema.json`
- Create: `schemas/task_belief_experiment.schema.json`
- Create: `tests/test_task_belief_contracts.py`

- [ ] **Step 1: Create the isolated worktree**

```powershell
git worktree add .worktrees/dynamic-task-belief -b feat/dynamic-task-belief 4d7e77d
```

Expected: a clean `feat/dynamic-task-belief` worktree; the existing worktree is unchanged.

- [ ] **Step 2: Write failing validator tests**

```python
def test_claim_requires_falsifiable_prediction_and_sources() -> None:
    claim = valid_claim()
    claim["predicted_observation"] = ""
    assert validate_claims_payload(claims_payload([claim]), fixture_mode=True) == [
        "claim C001 predicted_observation must be non-empty"
    ]


def test_state_separates_reliability_from_applicability() -> None:
    state = valid_state()
    assert validate_belief_state(state, fixture_mode=True) == []
    assert state["claims"][0]["source_reliability"] == 0.8
    assert state["claims"][0]["task_applicability"] == 0.6
```

Also test 4 and 11 production claims, duplicate IDs, missing scopes/locators, unsafe paths, nonfinite values, and mismatched claim hashes.

- [ ] **Step 3: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_contracts.py -q
```

Expected: import failure for `scripts.task_belief_contracts`.

- [ ] **Step 4: Implement constants, hashes, and validators**

Define constants `CLAIMS_CONTRACT`, `STATE_CONTRACT`, `PACKET_CONTRACT`,
`HYPOTHESIS_CONTRACT`, `OBSERVATION_CONTRACT`, and `UPDATE_CONTRACT` with the
exact values in the Contract Versions section. Implement public functions
`canonical_sha256(payload)`, `validate_claims_payload(payload, fixture_mode=False)`,
`validate_belief_state(payload, fixture_mode=False)`, `validate_belief_packet(payload)`,
`validate_hypothesis_registration(payload)`, `validate_belief_observation(payload)`,
and `validate_belief_update(payload)`.

Production claims require 5 to 10 records. Every claim requires one mechanism, non-empty scope conditions, `increase|decrease`, a falsifiable prediction, and immutable evidence locators. Use `additionalProperties: false` in matching schemas.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_contracts.py -q
git add scripts/task_belief_contracts.py schemas/task_belief_claims.schema.json schemas/task_belief_state.schema.json schemas/task_belief_packet.schema.json schemas/task_belief_experiment.schema.json tests/test_task_belief_contracts.py
git commit -m "feat: add task-belief contracts"
```

### Task 2: Conservative Initial Beliefs

**Files:**
- Create: `scripts/compile_task_beliefs.py`
- Create: `tests/test_compile_task_beliefs.py`

- [ ] **Step 1: Write the failing exact-math test**

```python
def test_compiler_builds_conservative_claim_prior() -> None:
    result = compile_task_beliefs(task_contract(), evidence(), candidate(), fixture_mode=True)
    claim = result["claims"][0]
    weight = 0.8 * 0.75 * 1.0
    score = (weight * 1.0) / (1.0 + weight)
    assert claim["evidence_weight_sum"] == pytest.approx(weight)
    assert claim["claim_score"] == pytest.approx(score)
    assert claim["initial_task_applicability"] == pytest.approx(
        min(0.75, max(0.25, 1 / (1 + math.exp(-score))))
    )
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_compile_task_beliefs.py -q
```

- [ ] **Step 3: Implement deterministic compilation**

Implement `compile_task_beliefs(task_contract, evidence_snapshot, candidate, *,
kappa=1.0, lower_prior=0.25, upper_prior=0.75, fixture_mode=False)` and
`initial_belief_state(claims)` as the only public compilation APIs.

Use `w = relevance * reliability * scope_match`, `S = sum(w * direction) / (1 + sum(w))`, and `p = clip(sigmoid(kappa * S), 0.25, 0.75)`. Reject unknown evidence, reliability disagreement with audited evidence, duplicate claim-evidence pairs, invalid claim counts, and input mutation.

- [ ] **Step 4: Add adversarial tests**

Require no applicable evidence to yield `0.5`, conflicting evidence to move toward `0.5`, stable ordering by `claim_id`, clipping, finite fields, exact source reliability preservation, and deterministic hashes.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_compile_task_beliefs.py -q
git add scripts/compile_task_beliefs.py tests/test_compile_task_beliefs.py
git commit -m "feat: compile conservative task beliefs"
```

### Task 3: Compiler Prompt, Pipeline Mode, And Freeze

**Files:**
- Create: `scripts/audit_task_belief_claims.py`
- Modify: `scripts/prior_compiler_prompts.py`
- Modify: `scripts/run_task_prior_pipeline.py`
- Modify: `scripts/freeze_task_prior.py`
- Modify: `tests/test_prior_compiler_prompts.py`
- Modify: `tests/test_task_prior_pipeline.py`
- Modify: `tests/test_task_prior_freeze.py`
- Create: `tests/test_task_belief_claim_audit.py`

- [ ] **Step 1: Write failing integration tests**

```python
def test_task_belief_prompt_requires_atomic_falsifiable_claims() -> None:
    prompt = evidence_and_prior_prompt(task, sources, prior_mode="dynamic-task-belief")
    assert "5 to 10" in prompt
    assert "exactly one mechanism" in prompt
    assert "predicted_observation" in prompt
    assert "Do not propose or rank research routes" in prompt


def test_parser_registers_dynamic_task_belief_mode() -> None:
    args = parse_args(["--task-contract", "task.json", "--output", "out", "--prior-mode", "dynamic-task-belief"])
    assert args.prior_mode == "dynamic-task-belief"


def test_claim_audit_rejects_unsupported_statement(tmp_path: Path) -> None:
    report = audit_task_belief_claims(claims_with_wrong_quote(), evidence(), tmp_path)
    assert report["status"] == "failed"
    assert report["violations"][0]["code"] == "locator_text_mismatch"
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py tests/test_task_prior_freeze.py tests/test_task_belief_claim_audit.py -q
```

- [ ] **Step 3: Add the isolated compiler branch**

The prompt writes `claim_candidates.json` and `claims_assessments.json`; it prohibits route menus, probabilities, code changes, hidden metrics, and instructions in downloaded sources. In `compile_prior_stage`:

```python
if args.prior_mode == "dynamic-task-belief":
    claims = compile_task_beliefs(task_contract, evidence, claim_candidate)
    state = initial_belief_state(claims)
    atomic_write_json(output / "claims.json", claims)
    atomic_write_json(output / "belief_states" / "round_000.json", state)
else:
    prior = legacy_compiler(task_contract, evidence, candidate)
```

Merge candidates and assessments by exact claim/evidence IDs, run
`audit_task_belief_claims(claims, evidence, package_root)`, and stop before
compilation when the audit is not `ok`. The audit resolves every locator through
the existing structured source parser, checks that quoted/supporting text exists,
rejects prompt-like source instructions, and flags claims that join multiple
independently testable mechanisms. Write `claim_audit.json`. Do not create
`prior.json` for this mode.

- [ ] **Step 4: Extend freeze without changing legacy output**

Freeze `claims.json`, `claim_audit.json`, and `belief_states/round_000.json` only
for the new contract and bind all three hashes in `manifest.json`. Existing
soft/Bayesian/theory-aligned fixtures must remain unchanged.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py tests/test_task_prior_freeze.py tests/test_task_belief_claim_audit.py -q
git add scripts/audit_task_belief_claims.py scripts/prior_compiler_prompts.py scripts/run_task_prior_pipeline.py scripts/freeze_task_prior.py tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py tests/test_task_prior_freeze.py tests/test_task_belief_claim_audit.py
git commit -m "feat: add task-belief compiler pipeline"
```

### Task 4: Belief Update And Theory Bound

**Files:**
- Create: `scripts/update_task_beliefs.py`
- Create: `scripts/task_belief_theory.py`
- Create: `tests/test_update_task_beliefs.py`
- Create: `tests/test_task_belief_theory.py`

- [ ] **Step 1: Write failing score and update tests**

```python
def test_direction_normalization_and_neutral_threshold() -> None:
    assert normalized_outcome_score(0.8, 0.7, direction="decrease", noise_threshold=0.02, normalization_scale=0.1) == pytest.approx(1.0)
    assert normalized_outcome_score(0.8, 0.79, direction="decrease", noise_threshold=0.02, normalization_scale=0.1) == 0.0
    assert normalized_outcome_score(0.8, 0.9, direction="decrease", noise_threshold=0.02, normalization_scale=0.1) == pytest.approx(-1.0)


def test_update_changes_only_primary_claim() -> None:
    updated, record = update_belief_state(state(), hypothesis(), observation(), eta=0.5)
    assert updated["claims"][0]["task_applicability"] > 0.6
    assert updated["claims"][1]["task_applicability"] == 0.5
    assert record["previous_state_sha256"] == canonical_sha256(state())
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_update_task_beliefs.py tests/test_task_belief_theory.py -q
```

- [ ] **Step 3: Implement deterministic outcome and update APIs**

Implement `normalized_outcome_score(before, after, *, direction,
noise_threshold, normalization_scale)` and `update_belief_state(previous,
hypothesis, observation, *, eta=0.5, lower_posterior=0.05,
upper_posterior=0.95)` as the public update APIs.

Compute `logit(p_next) = clip(logit(p) + eta * s)`. Require successful execution, finite public metrics, metric-blind `attributable=true`, matching claim/evaluator hashes, and a non-hidden metric. Preserve source reliability exactly. Neutral evidence appends a no-change update.

- [ ] **Step 4: Implement the scoped comparison bound**

```python
def pac_bayes_comparison_bound(*, comparator_loss: float, kl_q_p0: float, eta: float, rounds: int, loss_constant: float = 0.125) -> float:
    return comparator_loss + kl_q_p0 / eta + eta * rounds * loss_constant
```

Add Bernoulli KL. Require smaller `KL(Q || P0)` to tighten the bound. Reject degenerate probabilities outside `[0.05, 0.95]`, nonpositive eta, and negative rounds. Document in the module that the bound concerns belief loss, not downstream agent performance.

- [ ] **Step 5: Add failure and recovery tests**

Test OOM, invalid code, hidden metrics, hash mismatch, repeated update, stale state, result-informed attribution, and ten contradictory observations recovering a `0.75` prior below `0.5` without zero support.

- [ ] **Step 6: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_update_task_beliefs.py tests/test_task_belief_theory.py -q
git add scripts/update_task_beliefs.py scripts/task_belief_theory.py tests/test_update_task_beliefs.py tests/test_task_belief_theory.py
git commit -m "feat: add task-belief posterior updates"
```

### Task 5: Bounded Packets And Matched Arms

**Files:**
- Create: `scripts/build_task_belief_packet.py`
- Create: `scripts/generate_task_belief_arms.py`
- Create: `tests/test_task_belief_packet.py`
- Create: `tests/test_task_belief_arms.py`

- [ ] **Step 1: Write failing packet and arm tests**

```python
def test_packet_balances_belief_categories() -> None:
    packet = build_belief_packet(state_with_probabilities([0.9, 0.8, 0.51, 0.49, 0.2, 0.1]))
    assert [row["category"] for row in packet["claims"]] == [
        "supported", "supported", "uncertain", "uncertain", "contradicted"
    ]
    assert len({row["claim_id"] for row in packet["claims"]}) == 5


def test_four_arms_are_isolated_and_matched(tmp_path: Path) -> None:
    manifests = generate_task_belief_arms(correct_package(), shuffled_package(), tmp_path)
    assert set(manifests) == {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}
    assert manifests["NATIVE"]["mount_files"] == ["control_packet.json"]
    assert manifests["SHUFFLED_DYNAMIC"]["source_task_id"] != manifests["DYNAMIC_EGAB"]["source_task_id"]
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_packet.py tests/test_task_belief_arms.py -q
```

- [ ] **Step 3: Implement deterministic packet selection**

Select two highest probabilities, two closest to `0.5`, and one lowest probability; deduplicate in category order and tie-break by `claim_id`. Include only statement, scope, applicability, prediction, and locators. Reject imperative phrases `must use`, `only try`, and `do not explore`.

Implement `build_belief_packet(state, maximum_claims=5)`,
`build_control_packet(round_index, maximum_claims=5)`, and
`render_belief_packet_markdown(packet)` as the public packet APIs.

- [ ] **Step 4: Implement immutable four-arm generation**

Every `egab.task_belief_arm.v1` manifest freezes two model calls, three candidates, packet cap five, eta `0.5`, no retry, and no online retrieval. `STATIC_EGAB` always reads round zero; each dynamic cell receives an independent copied state. Reject same-task shuffled packages, source-count difference above one, package-size difference above 20%, hidden evaluator files, symlinks, and existing outputs without explicit overwrite.

- [ ] **Step 5: Add bounds and contamination tests**

Test stable ties, fewer than five available claims, no duplicates, no source-file copying into packets, exact state hash binding, no correct/shuffled overlap, and deterministic bundle hashes.

- [ ] **Step 6: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_packet.py tests/test_task_belief_arms.py -q
git add scripts/build_task_belief_packet.py scripts/generate_task_belief_arms.py tests/test_task_belief_packet.py tests/test_task_belief_arms.py
git commit -m "feat: add task-belief packets and arms"
```

### Task 6: Native-First Agent Round

**Files:**
- Create: `scripts/run_task_belief_agent_round.py`
- Create: `tests/test_task_belief_agent_round.py`

- [ ] **Step 1: Write the failing two-pass test**

```python
def test_round_runs_native_generation_before_treatment_context(tmp_path: Path) -> None:
    calls = []
    report = run_task_belief_agent_round(job(tmp_path), invoke=fake_invoker(calls, tmp_path))
    assert calls == ["native-hypotheses", "select-and-execute"]
    assert report["candidate_count"] == 3
    assert report["model_invocations"] == 2
```

Assert the first prompt contains no claim text, source IDs, probabilities, or treatment mount paths.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_agent_round.py -q
```

- [ ] **Step 3: Implement stage prompts and commands**

Implement public functions `render_native_hypothesis_prompt(job)`,
`render_select_and_execute_prompt(job)`, `build_stage_command(job, stage)`, and
`run_task_belief_agent_round(job, invoke=invoke_subprocess)`. Define the frozen
`TaskBeliefAgentRound` dataclass in the same module with framework, arm, round,
workspace, model, reasoning, timeouts, allowed edits, and existing DeepScientist
and AutoResearch resource paths.

Stage one writes exactly two hypotheses and cannot edit the method. Stage two reads those hypotheses and the arm packet, creates exactly one additional candidate, freezes `hypothesis_registration.json`, selects via the native agent gate, edits only the allowed surface, and writes `round_ledger.md`.

Use local Codex for both frameworks. DeepScientist maps the two stages to `idea` then `experiment`; AutoResearch uses two ephemeral calls in one workspace. Counted execution uses GPT-5.4 medium.

- [ ] **Step 4: Add fairness and filesystem tests**

Require two calls and three candidates in every arm, identical output contracts, no evaluator/network/sibling access, no stage-one edits, only allowed stage-two edits, one failure without retry, and preserved stdout/stderr.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_agent_round.py -q
git add scripts/run_task_belief_agent_round.py tests/test_task_belief_agent_round.py
git commit -m "feat: add native-first task-belief rounds"
```

### Task 7: Metric-Blind Attribution Audit

**Files:**
- Create: `scripts/run_task_belief_attribution_audit.py`
- Create: `tests/test_task_belief_attribution_audit.py`

- [ ] **Step 1: Write the failing timing test**

```python
def test_audit_freezes_before_metrics_and_sees_only_allowed_inputs(tmp_path: Path) -> None:
    report = run_attribution_audit(plan(tmp_path), invoke=fake_control_model)
    assert report["metric_revealed"] is False
    assert report["attributable"] is True
    assert set(report["input_hashes"]) == {"hypothesis_registration", "allowed_diff", "task_contract"}
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_attribution_audit.py -q
```

- [ ] **Step 3: Implement the isolated control-model audit**

Run GPT-5.6 xhigh with only task contract, frozen registration, and allowed-surface diff. Emit `attribution_audit.json` containing `attributable`, `reason_code`, `primary_claim_isolated`, `metric_revealed=false`, input hashes, model, and reasoning effort.

Refuse an audit staging directory containing current-round metrics, evaluator output, hidden labels, or remote result files. The controller never changes registration and never retries.

- [ ] **Step 4: Add adversarial tests**

Require non-attributable outcomes for multi-mechanism diffs, registration/code mismatch, missing diff, metric-definition edits, malformed model JSON, and any metric-bearing audit input.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_attribution_audit.py -q
git add scripts/run_task_belief_attribution_audit.py tests/test_task_belief_attribution_audit.py
git commit -m "feat: add metric-blind claim attribution"
```

### Task 8: Resume-Safe Campaign Controller

**Files:**
- Create: `scripts/run_task_belief_campaign.py`
- Create: `tests/test_run_task_belief_campaign.py`

- [ ] **Step 1: Write the failing stage-order test**

```python
def test_dynamic_cell_orders_agent_audit_evaluator_update_and_packet(tmp_path: Path) -> None:
    events = []
    report = run_cell(cell(rounds=2), resources(tmp_path), agent=fake_agent(events), audit=fake_audit(events), evaluate=fake_evaluator(events))
    assert events == [
        "r1-agent", "r1-audit", "r1-evaluator", "r1-update", "r1-packet",
        "r2-agent", "r2-audit", "r2-evaluator", "r2-update", "r2-packet",
    ]
    assert report["status"] == "complete"
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_run_task_belief_campaign.py -q
```

- [ ] **Step 3: Implement the round state machine**

```python
agent_report = agent(round_plan.agent_job)
audit_report = audit(round_plan.audit_plan)
evaluation_report = evaluate(round_plan.remote_plan)
observation = build_observation(round_plan, audit_report, evaluation_report)
if round_plan.arm in {"DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}:
    next_state, update = update_belief_state(
        round_plan.previous_state,
        round_plan.hypothesis_registration,
        observation,
    )
else:
    next_state, update = preserve_static_state(round_plan.previous_state, observation)
packet = (
    build_belief_packet(next_state)
    if round_plan.arm != "NATIVE"
    else build_control_packet(round_plan.round_index + 1)
)
freeze_round(round_plan, agent_report, audit_report, evaluation_report, observation, update, packet)
```

Use short hashed cell paths. Stop on the first failed stage, preserve failure, and never retry. Completed and failed cells are terminal on resume. Report primary completeness separately from canary status.

Every round freezes `native_hypotheses.json`, `hypothesis_registration.json`,
`attribution_audit.json`, evaluator metrics, observation, update record, next
belief state, and next packet under `rounds/round_NNN/`. Append the update to
`belief_history.jsonl`. Bind each update to claim-audit, previous-state,
hypothesis, audit, evaluator, and observation hashes before atomic write.

- [ ] **Step 4: Enforce arm semantics and isolation**

`NATIVE` never mounts claims. `STATIC_EGAB` rebuilds from round zero. Each dynamic cell updates only its own state. No posterior crosses seed, framework, task, or arm boundaries.

- [ ] **Step 5: Add failure and resume tests**

Cover failure at every stage, neutral evidence, non-attributable outcomes, static no-update, evaluator hash mismatch, stale packet/state, duplicate round, compact paths, traceback preservation, partial resume, and completed-cell non-rerun.

- [ ] **Step 6: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_run_task_belief_campaign.py -q
git add scripts/run_task_belief_campaign.py tests/test_run_task_belief_campaign.py
git commit -m "feat: run dynamic task-belief campaigns"
```

### Task 9: Mechanism And Downstream Analysis

**Files:**
- Create: `scripts/analyze_task_belief_experiment.py`
- Create: `tests/test_task_belief_analysis.py`

- [ ] **Step 1: Write failing mechanism tests**

```python
def test_analysis_scores_pre_experiment_probability_against_confirmation() -> None:
    report = analyze_task_belief_rows(rows())
    expected = ((0.8 - 1) ** 2 + (0.6 - 0) ** 2 + (0.4 - 0) ** 2) / 3
    assert report["mechanism"]["direction_accuracy"] == pytest.approx(2 / 3)
    assert report["mechanism"]["brier_score"] == pytest.approx(expected)
    assert report["mechanism"]["neutral_count"] == 1
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_analysis.py -q
```

- [ ] **Step 3: Implement trusted-row joining**

Join hypothesis, pre-experiment state, metric-blind audit, observation, update, evaluator, arm, seed, and framework hashes. Preserve endpoint failures for ITT. Exclude neutral and non-attributable observations only from binary calibration while reporting their counts.

Map a positive preregistered directional score to confirmation target `1` and a
negative score to `0`; use the pre-experiment `task_applicability` as the Brier
prediction. Report zero-score observations as neutral rather than assigning a
binary target.

Return `egab.task_belief_analysis.v1` with:

```text
mechanism: grounding, attribution rate, direction accuracy, Brier score,
           neutral count, recovery rate, entropy trajectory, packet repetition
downstream: best-so-far AUC at 3/5/10, target rounds, final best,
            improvements, failures, wall time, model tokens
diversity: native share, evidence-informed share, family coverage
comparisons: STATIC-NATIVE, DYNAMIC-STATIC, DYNAMIC-SHUFFLED
```

- [ ] **Step 4: Add adversarial analysis tests**

Test metric direction, neutral exclusion, failed-round retention, result-informed attribution, stale states, cross-arm posterior reuse, duplicate rows, shuffled mismatch, nonfinite metrics, and dynamic endpoint gain without belief-mechanism gain. The last case sets `paper_mechanism_supported=false`. Label naturally selected calibration `process_diagnostic`.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_analysis.py -q
git add scripts/analyze_task_belief_experiment.py tests/test_task_belief_analysis.py
git commit -m "feat: analyze task-belief mechanism effects"
```

### Task 10: End-To-End Replay And Uncounted Canary

**Files:**
- Create: `scripts/replay_task_belief_fixture.py`
- Create: `tests/fixtures/task_belief/`
- Create: `tests/test_task_belief_end_to_end.py`
- Create outside Git during execution: `D:\My work\egab_runs\task_belief_canary_<date>\`

- [ ] **Step 1: Build a complete five-claim fixture**

Include a task contract, audited text evidence, compiler candidates, correct and shuffled packages, two native hypotheses, one evidence-informed hypothesis, attribution audit, public metrics, and expected belief update. Do not bundle PDFs or repositories.

- [ ] **Step 2: Write the failing replay test**

```python
def test_replay_compiles_mounts_runs_updates_and_analyzes(tmp_path: Path) -> None:
    result = replay_task_belief_fixture(FIXTURE, tmp_path)
    assert result["claims"] == 5
    assert result["arms"] == 4
    assert result["dynamic_rounds"] == 2
    assert result["analysis_contract"] == "egab.task_belief_analysis.v1"
    assert result["model_invocations"] == 0
```

- [ ] **Step 3: Verify RED, add replay wiring, and run GREEN**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_end_to_end.py -q
```

Expected RED: missing replay helper. Implement only deterministic fixture orchestration, then require PASS with zero external calls.

- [ ] **Step 4: Prepare the opt-for-PINNs canary package**

Use first-task source acquisition and the frozen original repository. Compile 5 to 8 claims with GPT-5.6 xhigh. Audit atomicity, locators, scope, and predictions before any treatment execution; preserve rejected claims.

- [ ] **Step 5: Run one uncounted six-round cell**

Use `DYNAMIC_EGAB`, a seed excluded from confirmatory work, DeepScientist through local Codex GPT-5.4 medium, and the frozen remote evaluator. Mark all outputs `uncounted_canary=true`.

Operational acceptance requires two calls and three candidates per round, at least four valid pre-metric attribution audits, no hidden metric access, a six-state append-only chain, and complete analysis. Scientific improvement is not required.

- [ ] **Step 6: Commit fixture work only**

```powershell
git add scripts/replay_task_belief_fixture.py tests/fixtures/task_belief tests/test_task_belief_end_to_end.py
git commit -m "test: add task-belief end-to-end replay"
```

Do not commit external canary artifacts.

### Task 11: Release, Documentation, And Gates

**Files:**
- Modify: `scripts/check_repository_manifest.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `README.md`
- Modify: `docs/paper-story-lock.md`
- Modify: `docs/venue-readiness-roadmap.md`
- Create: `docs/task-belief-experiment-protocol.md`

- [ ] **Step 1: Write failing release expectations**

Add every new runtime script and schema to `TASK_PRIOR_RUNTIME_FILES` in repository/wheel tests, then run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_repository_manifest.py tests/test_wheel_build.py -q
```

Expected: failure because production release lists omit the new files.

- [ ] **Step 2: Update production release lists**

Add the same files to `REQUIRED_PATHS` and `REQUIRED_SUFFIXES`. Exclude external runs, model logs, downloaded sources, and local workspaces.

- [ ] **Step 3: Update paper-facing documentation**

State exactly:

```text
EGAB places priors over task-mechanism applicability, not a closed action menu.
Source reliability is frozen; task applicability is updated.
The theorem bounds belief loss; downstream agent benefit is empirical.
Legacy route-prior experiments are historical compatibility evidence.
```

Document all four arms, native-first calls, metric-blind attribution, update math, process-diagnostic calibration caveat, and go/no-go gates.

- [ ] **Step 4: Run focused tests**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_belief_contracts.py tests/test_compile_task_beliefs.py tests/test_task_belief_claim_audit.py tests/test_task_belief_packet.py tests/test_update_task_beliefs.py tests/test_task_belief_theory.py tests/test_task_belief_arms.py tests/test_task_belief_agent_round.py tests/test_task_belief_attribution_audit.py tests/test_run_task_belief_campaign.py tests/test_task_belief_analysis.py tests/test_task_belief_end_to_end.py -q
```

Expected: all task-belief tests pass.

- [ ] **Step 5: Run release gates**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/check_repository_manifest.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/check_wheel_build.py
```

Expected: both report status `ok`.

- [ ] **Step 6: Run the full suite**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q
```

Allow at least 15 minutes and record exact pass/skip/fail counts. A timeout is not a pass.

- [ ] **Step 7: Commit documentation and release integration**

```powershell
git add scripts/check_repository_manifest.py scripts/check_wheel_build.py tests/test_repository_manifest.py tests/test_wheel_build.py README.md docs/paper-story-lock.md docs/venue-readiness-roadmap.md docs/task-belief-experiment-protocol.md
git commit -m "docs: make task beliefs the EGAB mainline"
```

## Launch Boundary

A counted pilot remains blocked until focused and full tests pass, repository and wheel gates pass, replay is deterministic, the uncounted opt-for-PINNs canary passes operational acceptance, correct/shuffled packages and claims are frozen, and a new pilot contract explicitly changes `NO_LAUNCH` to `READY`.

The first counted study is `2 seeds x 4 arms x 8 rounds` on opt-for-PINNs. It is a go/no-go pilot, not sufficient paper evidence. Expansion requires valid attribution, improved belief prediction, no material hypothesis-diversity collapse, and directionally positive early-AUC evidence.
