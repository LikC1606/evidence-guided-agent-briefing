# EGAB Frozen Bayesian Prior Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a paper-facing EGAB mode that deterministically compiles pre-run evidence into a frozen categorical route prior, exposes matched no-prior/evidence-only/uniform/informative arms, and measures finite-budget early-search effects without adding an EGAB online optimizer.

**Architecture:** Preserve the existing task-local retrieval, evidence audit, freeze, and framework adapters. Add one domain-neutral probability compiler and an explicit `bayesian-prior` mode beside the legacy `soft-prior` mode. The downstream agent receives an immutable prior artifact; EGAB performs no update after the first task-local endpoint is observed.

**Tech Stack:** Python 3.12 standard library, JSON Schema draft 2020-12, pytest, existing EGAB task-prior pipeline, DeepScientist and AutoResearch adapters.

---

## File Map

- Create `scripts/bayesian_prior.py`: deterministic evidence-to-probability transform, validation helpers, and uniform projection.
- Create `schemas/bayesian_prior.schema.json`: frozen prior artifact contract.
- Create `tests/test_bayesian_prior.py`: probability, shrinkage, validation, and uniform-projection tests.
- Modify `scripts/task_prior_contracts.py`: register and validate the Bayesian prior contract.
- Modify `scripts/compile_soft_prior.py`: compile/render legacy and Bayesian priors without changing v1 behavior.
- Modify `scripts/prior_compiler_prompts.py`: request bounded evidence-route assessments in Bayesian mode.
- Modify `scripts/run_task_prior_pipeline.py`: add explicit `--prior-mode bayesian-prior` dispatch.
- Modify `scripts/freeze_task_prior.py`: validate and deterministically render either prior contract.
- Modify `scripts/generate_prior_arm_artifacts.py`: generate four Bayesian experiment arms while preserving the legacy three-arm default.
- Modify `scripts/task_prior_adapters.py`, `scripts/run_task_prior_agent_round.py`, and `scripts/task_prior_smoke_orchestrator.py`: accept the two new prior arms and state the frozen-prior boundary.
- Modify `scripts/generate_experiment_protocol.py`, `scripts/generate_benchmark_run_matrix.py`, `scripts/task_prior_experiment.py`, and `scripts/curate_valid_runs.py`: register the four-arm causal contract.
- Create `scripts/analyze_bayesian_prior_experiment.py`: early-horizon best-so-far AUC, Best@k, paired contrasts, and mechanism summaries.
- Create `tests/test_bayesian_prior_analysis.py`: metric-direction and paired-analysis tests.
- Modify focused task-prior tests and README method text.

The implementation does not add a database, runtime controller, posterior update, route enforcement, or task-specific route vocabulary.

### Task 1: Deterministic Evidence-To-Prior Transform

**Files:**
- Create: `scripts/bayesian_prior.py`
- Create: `tests/test_bayesian_prior.py`

- [ ] **Step 1: Write failing transform tests**

```python
from math import isclose

import pytest

from scripts.bayesian_prior import build_bayesian_prior_fields, uniform_prior_projection


def routes():
    return [
        {"route_id": "R1", "role": "candidate", "evidence_ids": ["E1"]},
        {"route_id": "R2", "role": "candidate", "evidence_ids": ["E2"]},
    ]


def assessments():
    return [
        {
            "evidence_id": "E1",
            "route_id": "R1",
            "task_relevance": 1.0,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": 1.0,
        },
        {
            "evidence_id": "E2",
            "route_id": "R2",
            "task_relevance": 0.5,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": -0.5,
        },
    ]


def test_supported_route_receives_more_prior_mass():
    result = build_bayesian_prior_fields(routes(), assessments())
    probabilities = {row["route_id"]: row["prior_probability"] for row in result["routes"]}
    assert probabilities["R1"] > probabilities["R2"]
    assert isclose(sum(probabilities.values()), 1.0, abs_tol=1e-12)
    assert 0.0 <= result["prior_strength"] <= 0.8


def test_sparse_assessment_shrinks_toward_uniform():
    result = build_bayesian_prior_fields(routes(), assessments()[:1])
    assert result["prior_strength"] < 0.8
    assert all(0.0 < row["prior_probability"] < 1.0 for row in result["routes"])


def test_unknown_evidence_or_route_is_rejected():
    broken = assessments()
    broken[0]["route_id"] = "R404"
    with pytest.raises(ValueError, match="unknown route_id"):
        build_bayesian_prior_fields(routes(), broken)


def test_uniform_projection_preserves_routes_and_removes_information():
    prior = {
        "contract_version": "egab.bayesian_prior.v1",
        "prior_kind": "evidence_conditioned",
        "prior_strength": 0.5,
        "prior_entropy": 0.4,
        "routes": [
            {**routes()[0], "prior_log_score": 1.0, "prior_probability": 0.8},
            {**routes()[1], "prior_log_score": 0.0, "prior_probability": 0.2},
        ],
    }
    projected = uniform_prior_projection(prior)
    assert projected["prior_kind"] == "uniform"
    assert projected["prior_strength"] == 0.0
    assert [row["prior_probability"] for row in projected["routes"]] == [0.5, 0.5]
    assert [row["route_id"] for row in projected["routes"]] == ["R1", "R2"]
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_bayesian_prior.py -q
```

Expected: collection fails because `scripts.bayesian_prior` does not exist.

- [ ] **Step 3: Implement the minimal deterministic transform**

Create `scripts/bayesian_prior.py` with these public interfaces:

```python
from __future__ import annotations

import copy
import math

ACTIONABLE_ROLES = {"candidate", "fallback"}
ASSESSMENT_FIELDS = (
    "task_relevance",
    "source_reliability",
    "applicability",
    "directional_support",
)


def _bounded(value: object, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{field} must be in [{low}, {high}]")
    return number


def _entropy(probabilities: list[float]) -> float:
    return -sum(value * math.log(value) for value in probabilities)


def build_bayesian_prior_fields(
    routes: list[dict[str, object]],
    assessments: list[dict[str, object]],
    *,
    temperature: float = 1.0,
    maximum_strength: float = 0.8,
) -> dict[str, object]:
    actionable = [copy.deepcopy(row) for row in routes if row.get("role") in ACTIONABLE_ROLES]
    if len(actionable) < 2:
        raise ValueError("Bayesian prior requires at least two actionable routes")
    route_ids = [str(row.get("route_id") or "") for row in actionable]
    if any(not value for value in route_ids) or len(route_ids) != len(set(route_ids)):
        raise ValueError("actionable route_id values must be present and unique")
    if temperature <= 0.0 or maximum_strength < 0.0 or maximum_strength > 1.0:
        raise ValueError("invalid prior transform parameters")

    declared_pairs = {
        (str(route["route_id"]), str(evidence_id))
        for route in actionable
        for evidence_id in route.get("evidence_ids", [])
    }
    scores = {route_id: 0.0 for route_id in route_ids}
    contributions: list[float] = []
    used_evidence: set[str] = set()
    for row in assessments:
        route_id = str(row.get("route_id") or "")
        evidence_id = str(row.get("evidence_id") or "")
        if route_id not in scores:
            raise ValueError(f"unknown route_id in assessment: {route_id}")
        if (route_id, evidence_id) not in declared_pairs:
            raise ValueError(
                f"unknown evidence-to-route assessment pair: {evidence_id} -> {route_id}"
            )
        relevance = _bounded(row.get("task_relevance"), "task_relevance", 0.0, 1.0)
        reliability = _bounded(row.get("source_reliability"), "source_reliability", 0.0, 1.0)
        applicability = _bounded(row.get("applicability"), "applicability", 0.0, 1.0)
        direction = _bounded(row.get("directional_support"), "directional_support", -1.0, 1.0)
        contribution = relevance * reliability * applicability * direction
        scores[route_id] += contribution
        contributions.append(contribution)
        used_evidence.add(evidence_id)

    logits = [scores[route_id] / temperature for route_id in route_ids]
    offset = max(logits)
    exponentials = [math.exp(value - offset) for value in logits]
    denominator = sum(exponentials)
    evidence_probabilities = [value / denominator for value in exponentials]
    coverage = min(1.0, len(used_evidence) / (2.0 * len(actionable)))
    certainty = sum(abs(value) for value in contributions) / len(contributions) if contributions else 0.0
    strength = min(maximum_strength, coverage * certainty)
    base = 1.0 / len(actionable)
    probabilities = [(1.0 - strength) * base + strength * value for value in evidence_probabilities]

    for route, log_score, probability in zip(actionable, logits, probabilities, strict=True):
        route["prior_log_score"] = log_score
        route["prior_probability"] = probability
    return {
        "prior_kind": "evidence_conditioned",
        "prior_strength": strength,
        "prior_entropy": _entropy(probabilities),
        "prior_transform": {
            "name": "log_evidence_pool_with_uniform_shrinkage",
            "temperature": temperature,
            "maximum_strength": maximum_strength,
        },
        "routes": actionable,
    }


def uniform_prior_projection(prior: dict[str, object]) -> dict[str, object]:
    projected = copy.deepcopy(prior)
    routes = projected.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("uniform projection requires routes")
    probability = 1.0 / len(routes)
    for route in routes:
        if not isinstance(route, dict):
            raise ValueError("uniform projection route must be an object")
        route["prior_log_score"] = 0.0
        route["prior_probability"] = probability
    projected["prior_kind"] = "uniform"
    projected["prior_strength"] = 0.0
    projected["prior_entropy"] = math.log(len(routes))
    return projected
```

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run the Step 2 command. Expected: `4 passed`.

- [ ] **Step 5: Commit the transform**

```powershell
git add scripts/bayesian_prior.py tests/test_bayesian_prior.py
git commit -m "feat: compile evidence-conditioned route probabilities"
```

### Task 2: Bayesian Prior Contract, Compilation, And Rendering

**Files:**
- Create: `schemas/bayesian_prior.schema.json`
- Modify: `scripts/task_prior_contracts.py`
- Modify: `scripts/compile_soft_prior.py`
- Modify: `scripts/freeze_task_prior.py`
- Modify: `tests/test_compile_soft_prior.py`
- Modify: `tests/test_task_prior_freeze.py`

- [ ] **Step 1: Add failing contract and rendering tests**

Append tests that build two candidate routes and two assessments, call
`compile_bayesian_prior(...)`, and assert:

```python
assert prior["contract_version"] == "egab.bayesian_prior.v1"
assert prior["prior_kind"] == "evidence_conditioned"
assert sum(row["prior_probability"] for row in prior["routes"]) == pytest.approx(1.0)
assert "Prior probability:" in render_prior_markdown(prior, evidence)
```

Add negative assertions for a probability sum different from one, non-finite
probability, unresolved evidence, and `prior_strength > 1`.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py -q
```

Expected: failure because `compile_bayesian_prior` and the v1 Bayesian contract do not exist.

- [ ] **Step 3: Add the JSON Schema and validator**

Define `BAYESIAN_PRIOR_CONTRACT = "egab.bayesian_prior.v1"` in
`scripts/task_prior_contracts.py`. Add `validate_bayesian_prior(payload,
accepted_evidence_ids)` that reuses the existing route field validation, requires
only `candidate` or `fallback` routes, validates finite numeric
`prior_probability` and `prior_log_score`, requires probabilities to sum to one
within `1e-9`, and validates `prior_strength` in `[0, 1]`.

Create `schemas/bayesian_prior.schema.json` with required package fields:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "egab.bayesian_prior.schema.v1",
  "type": "object",
  "required": [
    "contract_version", "task_objective", "task_contract",
    "evidence_snapshot_sha256", "prior_kind", "prior_strength",
    "prior_entropy", "prior_transform", "routes", "uncertainties"
  ],
  "properties": {
    "contract_version": {"const": "egab.bayesian_prior.v1"},
    "prior_kind": {"enum": ["evidence_conditioned", "uniform"]},
    "prior_strength": {"type": "number", "minimum": 0, "maximum": 1},
    "prior_entropy": {"type": "number", "minimum": 0},
    "routes": {
      "type": "array",
      "minItems": 2,
      "items": {
        "type": "object",
        "required": [
          "route_id", "role", "evidence_ids", "prior_probability",
          "prior_log_score"
        ],
        "properties": {
          "route_id": {"type": "string", "minLength": 1},
          "role": {"enum": ["candidate", "fallback"]},
          "evidence_ids": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "minLength": 1}
          },
          "prior_probability": {
            "type": "number",
            "exclusiveMinimum": 0,
            "exclusiveMaximum": 1
          },
          "prior_log_score": {"type": "number"}
        },
        "additionalProperties": true
      }
    }
  }
}
```

- [ ] **Step 4: Add explicit Bayesian compilation**

In `scripts/compile_soft_prior.py`, add:

```python
def compile_bayesian_prior(task_contract, evidence_snapshot, candidate):
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    routes = candidate.get("routes")
    assessments = candidate.get("route_evidence_assessments")
    if not isinstance(routes, list) or not isinstance(assessments, list):
        raise ValueError("Bayesian prior candidate requires routes and route_evidence_assessments")
    fields = build_bayesian_prior_fields(routes, assessments)
    prior = {
        "contract_version": BAYESIAN_PRIOR_CONTRACT,
        "task_objective": task_contract.get("task_objective", ""),
        "task_contract": copy.deepcopy(task_contract),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        **fields,
        "uncertainties": copy.deepcopy(candidate.get("uncertainties", [])),
    }
    accepted = {str(row["evidence_id"]) for row in evidence_snapshot["evidence"]}
    errors = validate_bayesian_prior(prior, accepted)
    if errors:
        raise ValueError("; ".join(errors))
    return prior
```

Make `render_prior_markdown` print package-level kind, strength, and entropy and
route-level probability/log score only for `egab.bayesian_prior.v1`. Keep legacy
v1 output byte-identical.

- [ ] **Step 5: Dispatch freeze validation by contract version**

In `scripts/freeze_task_prior.py`, select `validate_soft_prior` for
`egab.soft_prior.v1` and `validate_bayesian_prior` for
`egab.bayesian_prior.v1`. Reject any other contract. Do not weaken evidence
reconstruction, hash, or markdown-render checks.

- [ ] **Step 6: Verify GREEN and regression safety**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_bayesian_prior.py tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py -q
```

Expected: all focused tests pass and the original v1 fixture remains byte-stable.

- [ ] **Step 7: Commit the contract**

```powershell
git add schemas/bayesian_prior.schema.json scripts/task_prior_contracts.py scripts/compile_soft_prior.py scripts/freeze_task_prior.py tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py
git commit -m "feat: add frozen Bayesian prior contract"
```

### Task 3: Prior Compiler Prompt And Pipeline Mode

**Files:**
- Modify: `scripts/prior_compiler_prompts.py`
- Modify: `scripts/run_task_prior_pipeline.py`
- Modify: `tests/test_prior_compiler_prompts.py`
- Modify: `tests/test_task_prior_pipeline.py`

- [ ] **Step 1: Write failing mode-isolation tests**

Assert that legacy prompt text remains unchanged and Bayesian mode requires:

```text
route_evidence_assessments
task_relevance
source_reliability
applicability
directional_support
candidate or fallback
```

Assert parser choices accept `--prior-mode bayesian-prior`, default to
`soft-prior`, and the Bayesian handler calls `compile_bayesian_prior`.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py -q
```

- [ ] **Step 3: Parameterize the compiler prompt**

Change the signature to:

```python
def evidence_and_prior_prompt(
    task_contract: Path,
    sources: Path,
    *,
    prior_mode: str = "soft-prior",
) -> str:
```

For Bayesian mode, require two to four executable `candidate`/`fallback` routes
and one assessment row for each claimed evidence-to-route relationship. Require
all four bounded numeric fields and prohibit endpoint-derived scores. Do not ask
the LLM to normalize probabilities; the deterministic compiler owns that step.

- [ ] **Step 4: Add pipeline dispatch**

Add parser choice:

```python
parser.add_argument(
    "--prior-mode",
    choices=["soft-prior", "bayesian-prior"],
    default="soft-prior",
)
```

Pass the mode to the prompt. In `compile_prior_stage`, call
`compile_bayesian_prior` only for `bayesian-prior`; otherwise retain the current
function. Return `prior_contract_version` and `prior_kind` in the stage report.

- [ ] **Step 5: Verify GREEN**

Run the Step 2 command. Expected: all focused tests pass.

- [ ] **Step 6: Commit**

```powershell
git add scripts/prior_compiler_prompts.py scripts/run_task_prior_pipeline.py tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py
git commit -m "feat: compile Bayesian priors through task pipeline"
```

### Task 4: Four Physically Isolated Experiment Arms

**Files:**
- Modify: `scripts/generate_prior_arm_artifacts.py`
- Modify: `tests/test_prior_arm_artifacts.py`

- [ ] **Step 1: Write failing four-arm tests**

Create a frozen Bayesian fixture and assert:

```python
assert set(arms) == {"NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"}
assert not (root / "EVIDENCE_ONLY" / "prior.json").exists()
assert json.loads((root / "UNIFORM_PRIOR" / "prior.json").read_text())["prior_kind"] == "uniform"
assert json.loads((root / "EGAB_PRIOR" / "prior.json").read_text())["prior_kind"] == "evidence_conditioned"
assert evidence_hashes == {package_evidence_hash}
assert uniform_route_descriptions == egab_route_descriptions
assert uniform_probabilities != egab_probabilities
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_prior_arm_artifacts.py -q
```

- [ ] **Step 3: Implement explicit Bayesian arm generation**

Keep `generate_prior_arms(...)` unchanged. Add
`generate_bayesian_prior_arms(...)` that verifies a frozen Bayesian package,
copies evidence/sources into all nonempty arms, renders a uniform projection for
`UNIFORM_PRIOR`, and copies the evidence-conditioned prior into `EGAB_PRIOR`.
Use the existing bundle hash and immutable manifest format, adding `prior_kind`
to nonempty prior-arm manifests.

The uniform projection must be generated from the already frozen route set. It
must not call the LLM or rerun retrieval.

- [ ] **Step 4: Verify GREEN and legacy compatibility**

Run the Step 2 command. Expected: old three-arm tests and new four-arm tests pass.

- [ ] **Step 5: Commit**

```powershell
git add scripts/generate_prior_arm_artifacts.py tests/test_prior_arm_artifacts.py
git commit -m "feat: isolate uniform and informative prior arms"
```

### Task 5: Downstream Agent Semantics Without Online EGAB Control

**Files:**
- Modify: `scripts/task_prior_adapters.py`
- Modify: `scripts/run_task_prior_agent_round.py`
- Modify: `scripts/task_prior_smoke_orchestrator.py`
- Modify: `tests/test_task_prior_adapters.py`
- Modify: `tests/test_task_prior_agent_round.py`
- Modify: `tests/test_task_prior_smoke_orchestrator.py`

- [ ] **Step 1: Write failing arm and prompt tests**

Assert both frameworks accept `UNIFORM_PRIOR` and `EGAB_PRIOR`; both read the
same `prior.json`/`prior.md` paths; the prompt says the artifact was frozen before
round 1; and the prompt never says EGAB updates, samples, enforces, or rewrites a
route after feedback.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_task_prior_adapters.py tests/test_task_prior_agent_round.py tests/test_task_prior_smoke_orchestrator.py -q
```

- [ ] **Step 3: Register the new arms and startup wording**

Use one instruction for both prior arms:

```text
Read the frozen pre-run prior in egab_prior/prior.json and prior.md before the
first substantive decision. Treat route probabilities as initial task beliefs,
not endpoint evidence or mandatory actions. EGAB will not update these
probabilities; subsequent adaptation belongs to the research agent.
```

Keep `prior_use_trace.json` as mechanism data. Derive selected-route probability
after the run by joining its existing `initial_route_id` to the frozen
`prior.json`; do not enlarge the trace contract. Missing mechanism data must not
invalidate a completed endpoint.

- [ ] **Step 4: Verify GREEN**

Run the Step 2 command. Expected: focused adapter tests pass for both frameworks.

- [ ] **Step 5: Commit**

```powershell
git add scripts/task_prior_adapters.py scripts/run_task_prior_agent_round.py scripts/task_prior_smoke_orchestrator.py tests/test_task_prior_adapters.py tests/test_task_prior_agent_round.py tests/test_task_prior_smoke_orchestrator.py
git commit -m "feat: expose frozen priors to research agents"
```

### Task 6: Four-Arm Causal Protocol And Matrix

**Files:**
- Modify: `scripts/generate_experiment_protocol.py`
- Modify: `scripts/generate_benchmark_run_matrix.py`
- Modify: `scripts/task_prior_experiment.py`
- Modify: `scripts/curate_valid_runs.py`
- Modify: `tests/test_soft_prior_experiment_contract.py`
- Modify: `tests/test_task_prior_experiment.py`

- [ ] **Step 1: Write failing Bayesian protocol tests**

Add a new `prior_mode="bayesian-prior"` test while preserving existing
`soft-prior` assertions. Require canonical arms:

```python
["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
```

Require primary contrasts `EGAB_PRIOR - EVIDENCE_ONLY` and
`EGAB_PRIOR - UNIFORM_PRIOR`, shared evidence hashes across all three nonempty
arms, and matched task/framework/model/seed/budget/evaluator/start state.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_soft_prior_experiment_contract.py tests/test_task_prior_experiment.py -q
```

- [ ] **Step 3: Register `bayesian-prior` without rewriting legacy modes**

Add mode-specific constants instead of changing `SOFT_PRIOR_ARMS`. The Bayesian
protocol must define:

```python
BAYESIAN_PRIOR_ARMS = ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
```

The curation evidence snapshot set becomes all nonempty Bayesian arms. Bundle
hashes may differ, but evidence snapshot hashes must match. Missing or malformed
usage traces remain mechanism limitations, not endpoint exclusion reasons.

- [ ] **Step 4: Verify GREEN**

Run the Step 2 command. Expected: both legacy and Bayesian contracts pass.

- [ ] **Step 5: Commit**

```powershell
git add scripts/generate_experiment_protocol.py scripts/generate_benchmark_run_matrix.py scripts/task_prior_experiment.py scripts/curate_valid_runs.py tests/test_soft_prior_experiment_contract.py tests/test_task_prior_experiment.py
git commit -m "feat: register Bayesian prior experiment contract"
```

### Task 7: Early-Horizon Endpoint And Mechanism Analysis

**Files:**
- Create: `scripts/analyze_bayesian_prior_experiment.py`
- Create: `tests/test_bayesian_prior_analysis.py`

- [ ] **Step 1: Write failing metric tests**

```python
from scripts.analyze_bayesian_prior_experiment import normalized_utility, summarize_trajectory


def test_normalized_utility_handles_both_metric_directions():
    assert normalized_utility(0.7, baseline=0.5, target=0.9, direction="maximize") == 0.5
    assert normalized_utility(0.3, baseline=0.5, target=0.1, direction="minimize") == 0.5


def test_summary_uses_best_so_far_early_auc():
    result = summarize_trajectory(
        [0.0, 0.4, 0.2, 0.8],
        early_horizon=3,
    )
    assert result["best_at_1"] == 0.0
    assert result["best_at_3"] == 0.4
    assert result["early_best_so_far_auc"] == (0.0 + 0.4 + 0.4) / 3
    assert result["final_best"] == 0.8
```

Add paired-block tests requiring identical task/framework/seed keys and rejecting
post-hoc missing-arm repair.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_bayesian_prior_analysis.py -q
```

- [ ] **Step 3: Implement the analysis contract**

The script consumes frozen trajectory rows plus a preregistered task metric
configuration containing `direction`, numeric `baseline`, numeric `target`, and
`early_horizon`. Implement:

```python
def normalized_utility(value, *, baseline, target, direction):
    if direction == "maximize":
        denominator = target - baseline
        numerator = value - baseline
    elif direction == "minimize":
        denominator = baseline - target
        numerator = baseline - value
    else:
        raise ValueError("direction must be maximize or minimize")
    if denominator <= 0:
        raise ValueError("target must improve on baseline")
    return numerator / denominator


def summarize_trajectory(values, *, early_horizon):
    if not values or early_horizon < 1 or early_horizon > len(values):
        raise ValueError("invalid trajectory or early horizon")
    frontier = []
    incumbent = float("-inf")
    for value in values:
        incumbent = max(incumbent, float(value))
        frontier.append(incumbent)
    result = {
        "early_best_so_far_auc": sum(frontier[:early_horizon]) / early_horizon,
        "final_best": frontier[-1],
    }
    for horizon in (1, 3, 5, 10):
        if horizon <= len(frontier):
            result[f"best_at_{horizon}"] = frontier[horizon - 1]
    return result
```

Aggregate only preregistered valid cells. Produce per-task paired deltas,
bootstrap confidence intervals with a fixed analysis seed, top-prior adoption,
selected prior mass, and route-rank correlation. Label pooled statistics
exploratory until the main matrix is frozen.

- [ ] **Step 4: Verify GREEN**

Run the Step 2 command. Expected: focused metric tests pass.

- [ ] **Step 5: Commit**

```powershell
git add scripts/analyze_bayesian_prior_experiment.py tests/test_bayesian_prior_analysis.py
git commit -m "feat: analyze finite-budget prior effects"
```

### Task 8: Offline Rehearsal, Documentation, And Mainline Cleanup

**Files:**
- Modify: `tests/test_task_prior_end_to_end.py`
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-07-12-egab-frozen-bayesian-prior-design.md` only if implementation revealed a real contradiction
- Remove from this branch if still uncommitted: `scripts/project_ready_soft_prior.py`
- Restore only the associated uncommitted readiness-test additions in `tests/test_task_prior_readiness.py`

- [ ] **Step 1: Add a fixture-only end-to-end test**

The replay fixture must generate a Bayesian prior with two actionable routes,
freeze it, generate four arms, mount both frameworks, and compute synthetic
early-AUC summaries. Assert no arm contains a current-run endpoint and no prior
artifact changes after freeze.

- [ ] **Step 2: Run the complete focused rehearsal**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_bayesian_prior.py tests/test_compile_soft_prior.py tests/test_task_prior_freeze.py tests/test_prior_compiler_prompts.py tests/test_task_prior_pipeline.py tests/test_prior_arm_artifacts.py tests/test_task_prior_adapters.py tests/test_task_prior_agent_round.py tests/test_task_prior_smoke_orchestrator.py tests/test_soft_prior_experiment_contract.py tests/test_task_prior_experiment.py tests/test_bayesian_prior_analysis.py tests/test_task_prior_end_to_end.py -q
```

Expected: all focused tests pass with no warnings or network calls.

- [ ] **Step 3: Remove superseded uncommitted readiness projection work**

Before removal, verify `git status --short` still shows exactly the handoff files.
Delete the uncommitted `project_ready_soft_prior.py` and remove only its test
additions from `test_task_prior_readiness.py`. Do not revert committed readiness
validation or any user-authored changes. The Bayesian pipeline blocks malformed
probabilities, leakage, provenance failure, and no executable route; it does not
use a minimum source count as the paper mechanism.

- [ ] **Step 4: Update README paper positioning**

Document the frozen categorical prior, four main arms, and explicit non-goals:
no online EGAB update, no runtime controller, and no universal endpoint claim.
Keep legacy modes marked as compatibility surfaces rather than the paper mainline.

- [ ] **Step 5: Run repository verification**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q
git diff --check
git status --short
```

Expected: full suite passes; diff check is clean; only intentional files remain.

- [ ] **Step 6: Commit the offline-complete mainline**

```powershell
git add README.md tests/test_task_prior_end_to_end.py tests/test_task_prior_readiness.py
git commit -m "docs: make frozen Bayesian priors the paper mainline"
```

### Task 9: Three-Task Pilot Preparation Gate

**Files:**
- Create outside Git: `D:\My work\egab_runs\frozen_bayesian_prior_pilot_<date>\pilot_contract.json`
- Create outside Git: one immutable task package and four arm manifests per selected task

- [ ] **Step 1: Screen tasks before seeing treatment outcomes**

Require each task to have at least two executable mechanism-distinct routes, a
machine evaluator, 10 bounded rounds, one iteration short enough for the pilot,
and a numeric baseline/target normalization contract. Reject tasks that fail
these criteria before compiling priors.

- [ ] **Step 2: Freeze the pilot contract**

Use three tasks, both frameworks where runnable, seeds `11, 22, 33`, 10 rounds,
GPT-5.4 medium for downstream execution, GPT-5.6 xhigh for prior compilation and
analysis, no retries, and the four canonical arms. Record the primary early
horizon and metric direction before launch.

- [ ] **Step 3: Run one fixture-only dry matrix**

Generate all job manifests and arm mounts without invoking either downstream
model. Verify matched hashes, arm isolation, task context equality, and prior
freeze timestamps.

- [ ] **Step 4: Make a launch decision**

Launch the real pilot only if the offline rehearsal and dry matrix pass. Do not
modify priors, task selection, primary horizon, or normalization after any
treatment endpoint is observed. A failed pilot remains a valid result and is
analyzed before any new task or arm is introduced.

---

## Plan Self-Review

- Spec coverage: fixed pre-run prior, evidence-to-probability transform,
  conservative shrinkage, four main arms, mechanism traces, early AUC, matched
  analysis, and no online EGAB update are each mapped to a task.
- Scope: retrieval and downstream agent internals remain unchanged; the only new
  method component is the frozen probability compiler.
- Type consistency: the artifact contract is consistently
  `egab.bayesian_prior.v1`; experiment mode is consistently `bayesian-prior`;
  treatment arm is consistently `EGAB_PRIOR`; uniform control is consistently
  `UNIFORM_PRIOR`.
- Claim safety: `NO_PRIOR` alone cannot establish the Bayesian mechanism;
  `EVIDENCE_ONLY` and `UNIFORM_PRIOR` are mandatory controls.
- Launch safety: no counted experiment starts before the fixture rehearsal,
  complete focused suite, and dry matrix pass.
