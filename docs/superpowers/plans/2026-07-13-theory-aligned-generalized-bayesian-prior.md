# Theory-Aligned Generalized Bayesian Prior Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a versioned EGAB compiler whose reliability-weighted Gibbs prior, shrinkage behavior, theory diagnostics, and experiment arms implement the same preregistered mechanism.

**Architecture:** Preserve `egab.bayesian_prior.v1` and `bayesian-prior` as compatibility surfaces. Add `egab.bayesian_prior.v2` behind `theory-aligned-prior`, then extend frozen arm generation, protocol registration, route-probe manifests, and analysis without adding an online EGAB optimizer.

**Tech Stack:** Python 3.12 standard library, JSON Schema draft 2020-12, pytest, existing EGAB task-prior pipeline and DeepScientist/AutoResearch adapters.

---

## File Map

- Create `scripts/theory_aligned_prior.py` and `tests/test_theory_aligned_prior.py` for v2 mathematics.
- Create `schemas/bayesian_prior.v2.schema.json` and extend existing contract/compiler/freeze modules.
- Extend pipeline, arm, adapter, protocol, matrix, curation, and experiment modules for the new mode and `PERMUTED_PRIOR`.
- Create `scripts/generate_route_probe_matrix.py`, `schemas/route_probe_manifest.schema.json`, and tests.
- Create `scripts/theory_alignment.py` and tests; join its outputs in Bayesian analysis.
- Extend end-to-end, wheel, repository, README, and paper-facing documentation checks.

No task adds a learned calibrator, online posterior, route controller, task-specific route vocabulary, automatic retry, or treatment-driven task selection.

### Task 1: Reliability-Weighted Gibbs Transform

**Files:**
- Create: `scripts/theory_aligned_prior.py`
- Create: `tests/test_theory_aligned_prior.py`

- [ ] **Step 1: Write the failing exact-transform test**

```python
def test_transform_separates_reliability_from_direction() -> None:
    result = build_theory_aligned_prior_fields(routes(), assessments())
    by_id = {row["route_id"]: row for row in result["routes"]}
    assert by_id["R1"]["reliability_weight_sum"] == pytest.approx(1.5)
    assert by_id["R1"]["weighted_directional_sum"] == pytest.approx(0.5)
    assert by_id["R1"]["route_log_evidence"] == pytest.approx(0.2)
    assert by_id["R1"]["prior_probability"] > by_id["R2"]["prior_probability"]
    assert sum(row["prior_probability"] for row in result["routes"]) == pytest.approx(1.0)
```

Use two routes, two evidence IDs per route, weights `1.0` and `0.5`, and opposite directional supports. Assert defaults `lambda=1`, `T=1`, `n0=2`, `alpha_max=0.8`.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_theory_aligned_prior.py -q
```

Expected: import failure because the module does not exist.

- [ ] **Step 3: Implement the public transform**

Implement `build_theory_aligned_prior_fields(routes, assessments, *, neutral_pseudocount=1.0, temperature=1.0, effective_evidence_target=2.0, maximum_strength=0.8)`. Compute `weight = relevance * reliability * applicability`, `score = sum(weight * direction) / (neutral_pseudocount + sum(weight))`, and then the exact `n_eff`, coverage, amount, certainty, agreement, stable-softmax, and uniform-mixture formulas from the approved design. Reject duplicate/unknown evidence-route pairs, nonfinite values, invalid parameters, and fewer than two actionable routes. Deep-copy all route inputs.

- [ ] **Step 4: Add sparse, conflicting, and adversarial tests**

Require empty evidence to yield uniform mass and zero strength, conflicting evidence to reduce agreement and strength, duplicate pairs to fail, and input objects to remain unchanged.

- [ ] **Step 5: Add deterministic permutation**

Implement `permuted_prior_projection(prior: dict[str, object], *, permutation_seed: int) -> dict[str, object]` using `random.Random(permutation_seed)` over route indices. If the sampled permutation leaves the top-probability route unchanged, rotate the sampled index list by one position. Test preservation of probability multiset, route metadata, entropy, and strength; require the top route to change and record the seed/mapping.

- [ ] **Step 6: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_theory_aligned_prior.py -q
git add scripts/theory_aligned_prior.py tests/test_theory_aligned_prior.py
git commit -m "feat: add theory-aligned Gibbs prior transform"
```

### Task 2: V2 Contract, Compilation, And Freeze

**Files:**
- Create: `schemas/bayesian_prior.v2.schema.json`
- Modify: `scripts/task_prior_contracts.py`
- Modify: `scripts/compile_soft_prior.py`
- Modify: `scripts/freeze_task_prior.py`
- Modify: `tests/test_compile_soft_prior.py`
- Modify: `tests/test_task_prior_freeze.py`

- [ ] **Step 1: Write failing v2 tests**

```python
prior = compile_theory_aligned_prior(task_contract(), evidence(), candidate())
assert prior["contract_version"] == "egab.bayesian_prior.v2"
assert prior["prior_transform"]["name"] == "reliability_weighted_gibbs_with_uniform_shrinkage"
assert "Raw Gibbs probability:" in render_prior_markdown(prior, evidence())
assert "Final prior probability:" in render_prior_markdown(prior, evidence())
```

Add failures for missing intermediate route fields, nonfinite effective evidence, incorrect probability sum, and evidence hash mismatch.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py -q
```

- [ ] **Step 3: Add schema and validator**

Define `BAYESIAN_PRIOR_V2_CONTRACT = "egab.bayesian_prior.v2"` and `validate_bayesian_prior_v2(payload, accepted_evidence_ids)`. Require every v2 intermediate, transform parameter, evidence reference, normalized probability, strength, and entropy field. Keep v1 validation byte-compatible.

- [ ] **Step 4: Add compiler**

```python
def compile_theory_aligned_prior(task_contract, evidence_snapshot, candidate):
    fields = build_theory_aligned_prior_fields(
        candidate["routes"], candidate["route_evidence_assessments"]
    )
    prior = {
        "contract_version": BAYESIAN_PRIOR_V2_CONTRACT,
        "task_objective": task_contract.get("task_objective", ""),
        "task_contract": copy.deepcopy(task_contract),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        **fields,
        "uncertainties": copy.deepcopy(candidate.get("uncertainties", [])),
    }
    validate_or_raise(prior)
    return prior
```

- [ ] **Step 5: Freeze v2 without weakening old paths**

Dispatch v2 validation/rendering in `freeze_task_prior.py`. Preserve manifest hashing, source reconstruction, overwrite protection, and v1 rendered bytes.

- [ ] **Step 6: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_bayesian_prior.py tests/test_theory_aligned_prior.py tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py -q
git add schemas/bayesian_prior.v2.schema.json scripts/task_prior_contracts.py scripts/compile_soft_prior.py scripts/freeze_task_prior.py tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py
git commit -m "feat: freeze theory-aligned Bayesian prior artifacts"
```

### Task 3: Explicit Pipeline Mode

**Files:**
- Modify: `scripts/prior_compiler_prompts.py`
- Modify: `scripts/run_task_prior_pipeline.py`
- Modify: `tests/test_prior_compiler_prompts.py`
- Modify: `tests/test_task_prior_pipeline.py`

- [ ] **Step 1: Write failing parser and prompt tests**

Require `--prior-mode theory-aligned-prior`. The prompt must request the four bounded assessment fields but must not ask the model for probabilities, entropy, strength, effective sample size, or route outcomes.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py -q
```

- [ ] **Step 3: Add explicit dispatch**

Extend choices to `soft-prior`, `bayesian-prior`, and `theory-aligned-prior`. Call `compile_theory_aligned_prior` only for the new mode and return contract/transform metadata in the stage report.

- [ ] **Step 4: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py -q
git add scripts/prior_compiler_prompts.py scripts/run_task_prior_pipeline.py tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py
git commit -m "feat: expose theory-aligned prior pipeline mode"
```

### Task 4: Five Isolated Arms

**Files:**
- Modify: `scripts/generate_prior_arm_artifacts.py`
- Modify: `tests/test_prior_arm_artifacts.py`

- [ ] **Step 1: Write failing v2 arm tests**

Require `NO_PRIOR`, `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, `EGAB_PRIOR`, and diagnostic `PERMUTED_PRIOR`. Assert shared evidence hashes, identical route descriptions, preserved probability multiset/entropy/strength, changed top route, and no prior in evidence-only.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_arm_artifacts.py -q
```

- [ ] **Step 3: Implement v2 generator**

Implement `generate_theory_aligned_prior_arms(task_prior, output_root, *, permutation_seed, overwrite=False)`. Generate uniform and permuted projections only from the frozen v2 route set. Record `diagnostic_only`, seed, and route mapping. Add `--mode theory-aligned-prior` and required `--permutation-seed`; preserve existing defaults.

- [ ] **Step 4: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_arm_artifacts.py -q
git add scripts/generate_prior_arm_artifacts.py tests/test_prior_arm_artifacts.py
git commit -m "feat: add permuted prior diagnostic arm"
```

### Task 5: Adapter And Experiment Registration

**Files:**
- Modify: `scripts/task_prior_adapters.py`
- Modify: `scripts/run_task_prior_agent_round.py`
- Modify: `scripts/task_prior_smoke_orchestrator.py`
- Modify: `scripts/generate_experiment_protocol.py`
- Modify: `scripts/generate_benchmark_run_matrix.py`
- Modify: `scripts/task_prior_experiment.py`
- Modify: `scripts/curate_valid_runs.py`
- Modify: `tests/test_task_prior_adapters.py`
- Modify: `tests/test_task_prior_agent_round.py`
- Modify: `tests/test_task_prior_smoke_orchestrator.py`
- Modify: `tests/test_soft_prior_experiment_contract.py`
- Modify: `tests/test_task_prior_experiment.py`

- [ ] **Step 1: Write failing adapter tests**

Both frameworks must mount `PERMUTED_PRIOR` read-only under the existing frozen-prior paths. Valid traces require `prior_read=true`; missing traces remain mechanism limitations.

- [ ] **Step 2: Write failing protocol tests**

```python
assert protocol["primary_arms"] == ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
assert protocol["diagnostic_arms"] == ["PERMUTED_PRIOR"]
assert protocol["primary_comparisons"] == [
    {"control_arm": "EVIDENCE_ONLY", "treatment_arm": "EGAB_PRIOR"},
    {"control_arm": "UNIFORM_PRIOR", "treatment_arm": "EGAB_PRIOR"},
]
```

Require a separate diagnostic `EGAB_PRIOR - PERMUTED_PRIOR` comparison. The diagnostic arm must not enter primary block completeness or primary multiple-testing correction.

- [ ] **Step 3: Verify RED**

Run the five focused adapter/protocol/experiment test files. Expected: failures for the missing arm and mode.

- [ ] **Step 4: Register semantics and curation**

Add `PERMUTED_PRIOR` to frozen-prior mounts and mechanism traces. Keep separate primary/diagnostic constants. Match context, budget, model, seed, evaluator, evidence hash, start state, and route descriptions. Report diagnostic incompleteness separately.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_prior_adapters.py tests/test_task_prior_agent_round.py tests/test_task_prior_smoke_orchestrator.py tests/test_soft_prior_experiment_contract.py tests/test_task_prior_experiment.py -q
git add scripts/task_prior_adapters.py scripts/run_task_prior_agent_round.py scripts/task_prior_smoke_orchestrator.py scripts/generate_experiment_protocol.py scripts/generate_benchmark_run_matrix.py scripts/task_prior_experiment.py scripts/curate_valid_runs.py tests/test_task_prior_adapters.py tests/test_task_prior_agent_round.py tests/test_task_prior_smoke_orchestrator.py tests/test_soft_prior_experiment_contract.py tests/test_task_prior_experiment.py
git commit -m "feat: register theory-aligned prior experiment"
```

### Task 6: Frozen Route-Probe Contract

**Files:**
- Create: `scripts/generate_route_probe_matrix.py`
- Create: `tests/test_route_probe_matrix.py`
- Create: `schemas/route_probe_manifest.schema.json`

- [ ] **Step 1: Write failing matrix tests**

Require one job per frozen route and probe seed, one shared positive budget/evaluator hash, zero retries, frozen prior/bundle hashes, and an explicit prohibition on downstream mounting.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_route_probe_matrix.py -q
```

- [ ] **Step 3: Implement the pure builder**

Implement `build_route_probe_matrix(prior, *, task_id, seeds, budget, evaluator_sha256, prior_canonical_sha256, artifact_bundle_sha256)`. Reject duplicate seeds, invalid hashes, non-v2 priors, missing routes, and nonpositive budgets. Output deterministic jobs ordered by route then seed.

- [ ] **Step 4: Add schema, CLI, GREEN, and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_route_probe_matrix.py -q
git add scripts/generate_route_probe_matrix.py tests/test_route_probe_matrix.py schemas/route_probe_manifest.schema.json
git commit -m "feat: freeze route probe manifests"
```

### Task 7: Theory Alignment And Predicted Lift

**Files:**
- Create: `scripts/theory_alignment.py`
- Create: `tests/test_theory_alignment.py`
- Modify: `scripts/analyze_bayesian_prior_experiment.py`
- Modify: `tests/test_bayesian_prior_analysis.py`

- [ ] **Step 1: Write failing exact tests**

```python
report = theory_alignment(
    {"R1": .50, "R2": .28, "R3": .15, "R4": .07},
    {"R1": .55, "R2": .25, "R3": .15, "R4": .05},
    early_horizon=10,
)
assert report["alignment"] == pytest.approx(.121)
assert report["predicted_early_auc"] == pytest.approx(.832102, abs=1e-6)
assert report["uniform_predicted_early_auc"] == pytest.approx(.716894, abs=1e-6)
```

Add anti-aligned, uniform, incomplete-route, out-of-range outcome, and hash mismatch cases.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_theory_alignment.py -q
```

- [ ] **Step 3: Implement exact diagnostics**

```python
def expected_early_auc(success_probability: float, horizon: int) -> float:
    return sum(1 - (1 - success_probability) ** t for t in range(1, horizon + 1)) / horizon

def theory_alignment(prior_probabilities, route_outcomes, *, early_horizon):
    route_ids = sorted(prior_probabilities)
    if route_ids != sorted(route_outcomes):
        raise ValueError("prior and outcome route sets must match")
    uniform_probability = 1.0 / len(route_ids)
    r_dot_q = sum(route_outcomes[z] * prior_probabilities[z] for z in route_ids)
    r_dot_u = sum(route_outcomes[z] * uniform_probability for z in route_ids)
    alignment = r_dot_q - r_dot_u
    predicted = expected_early_auc(r_dot_q, early_horizon)
    uniform = expected_early_auc(r_dot_u, early_horizon)
    return {
        "alignment": alignment,
        "r_dot_q": r_dot_q,
        "r_dot_u": r_dot_u,
        "predicted_early_auc": predicted,
        "uniform_predicted_early_auc": uniform,
        "predicted_early_auc_lift": predicted - uniform,
        "predicted_lift_sign": 0 if alignment == 0 else (1 if alignment > 0 else -1),
    }
```

- [ ] **Step 4: Join predicted and observed effects**

Extend Bayesian analysis with preregistered route-probe outcomes. Report per-task predicted lift, observed paired `EGAB_PRIOR - UNIFORM_PRIOR` lift, sign concordance, and exploratory cross-task rank correlation. Missing probes cannot invalidate endpoint ITT.

- [ ] **Step 5: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_theory_alignment.py tests/test_bayesian_prior_analysis.py -q
git add scripts/theory_alignment.py tests/test_theory_alignment.py scripts/analyze_bayesian_prior_experiment.py tests/test_bayesian_prior_analysis.py
git commit -m "feat: test prior alignment against search effects"
```

### Task 8: Offline Rehearsal, Packaging, And Paper Mainline

**Files:**
- Modify: `tests/test_task_prior_end_to_end.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `scripts/check_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `README.md`
- Modify: `docs/paper-story-lock.md`
- Modify: `docs/venue-readiness-roadmap.md`

- [ ] **Step 1: Add a failing v2 end-to-end fixture**

The fixture compiles v2, freezes the package, generates five arms, mounts prior arms through both frameworks, generates route probes, computes aligned/anti-aligned synthetic diagnostics, scans leakage, and proves every frozen package byte remains unchanged.

- [ ] **Step 2: Add release-required files**

Require the v2 schema, transform, probe schema/generator, and theory module in repository and built-wheel checks.

- [ ] **Step 3: Update paper documents**

Replace obsolete `SOFT_PRIOR` mainline text with the versioned theory-aligned design. Keep historical v1/policy results labeled as compatibility evidence and describe route probes as analysis-only.

- [ ] **Step 4: Run focused rehearsal**

Run every v2 transform, contract, pipeline, arm, adapter, protocol, probe, theory, analysis, end-to-end, and package test file listed in Tasks 1-7.

- [ ] **Step 5: Run full verification and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q
git diff --check
git status --short
git add README.md docs/paper-story-lock.md docs/venue-readiness-roadmap.md tests/test_task_prior_end_to_end.py scripts/check_wheel_build.py scripts/check_repository_manifest.py tests/test_wheel_build.py tests/test_repository_manifest.py
git commit -m "docs: align EGAB paper mainline with theory"
```

### Task 9: Pilot Preparation Gate

**Files:**
- Create outside Git: `D:\My work\egab_runs\theory_aligned_pilot_<date>\pilot_contract.json`
- Create outside Git: immutable v2 package, five arm manifests, route-probe matrix, and dry job matrix per task

- [ ] **Step 1: Screen tasks treatment-blind**

Record route count, evaluator, development-only route heterogeneity, floor/ceiling status, iteration time, metric direction, baseline, target, and early horizon. Reject before treatment compilation if any frozen criterion fails.

- [ ] **Step 2: Freeze pilot**

Use three tasks, both runnable frameworks, seeds `11,22,33`, ten rounds, GPT-5.6 xhigh for compilation/control/analysis, GPT-5.4 medium for execution, no retries, four primary arms, one diagnostic arm, and separate probe seeds/budgets.

- [ ] **Step 3: Generate dry matrix**

Generate packages, arms, expected blocks, expected mechanism hashes, route probes, and jobs without model execution. Validate hashes, primary/diagnostic separation, equal budgets, forbidden probe mounts, and timestamps.

- [ ] **Step 4: Launch decision**

Launch only after all gates pass. Freeze transform defaults, tasks, routes, permutations, horizons, normalization, and expected blocks before endpoints. Expand to at least 34 complete paper blocks only through the preregistered pilot rule.

## Plan Self-Review

- Spec coverage: exact evidence weighting, strength formula, v2 contract, compatibility, three propositions, route probes, alignment, permuted prior, screening, power target, and launch gates all map to tasks.
- Completeness scan: no placeholder tokens, deferred implementation, or undefined public interface remains.
- Type consistency: contract `egab.bayesian_prior.v2`; mode `theory-aligned-prior`; diagnostic arm `PERMUTED_PRIOR`; analysis field `route_outcomes`.
- Claim safety: probe outcomes never enter prior construction or endpoint curation; diagnostic incompleteness cannot remove a primary block.
- Compatibility: v1, `bayesian-prior`, `soft-prior`, and historical policy artifacts remain readable and byte-stable.
