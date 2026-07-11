# External Symbolic Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build, freeze, and validate a 42-problem PMLB-backed symbolic benchmark plus a task-relevant EGAB treatment, then run the eight-job development pilot without retries.

**Architecture:** Keep source provenance, catalog validation, feature generation, calibration/selection, suite generation, policy compilation, and campaign execution as separate deterministic stages with JSON boundaries. The production catalog explicitly owns the 12-development/30-evaluation split; inner agents receive only anonymous public samples and arm-specific brief artifacts.

**Tech Stack:** Python 3.12, pytest, JSON Schema, PyYAML, SymPy, NumPy, PowerShell, Git, local Codex CLI 0.130.0, DeepScientist, AutoResearch.

---

## File Structure

### New Files

- `schemas/external_symbolic_source_catalog.schema.json`: production catalog structure and required provenance fields.
- `configs/external_symbolic_catalog_selection.json`: frozen source commit, counts, family balance, feature/runtime limits, and calibration thresholds.
- `scripts/external_symbolic_catalog.py`: catalog loading, schema checks, expression normalization, hashes, and duplicate fingerprints.
- `scripts/external_symbolic_sources.py`: structured PMLB metadata/data ingestion and source-audit records.
- `scripts/symbolic_feature_library.py`: bounded deterministic family feature generation.
- `scripts/calibrate_external_symbolic_catalog.py`: oracle/wrong-family calibration, ranking, deterministic split, and audit output.
- `tests/test_external_symbolic_catalog.py`: catalog/schema/duplicate tests.
- `tests/test_external_symbolic_sources.py`: PMLB provenance/domain extraction tests.
- `tests/test_symbolic_feature_library.py`: bounded feature-class and cap tests.
- `tests/test_external_symbolic_calibration.py`: oracle, difficulty, balance, and deterministic-selection tests.
- `benchmarks/external_symbolic_policy/source_catalog.json`: generated, checked-in 42-problem catalog.
- `benchmarks/external_symbolic_policy/selection_audit.json`: generated candidate exclusions, calibration results, and split audit.
- `benchmarks/external_symbolic_policy/source_manifest.json`: PMLB and publication provenance hashes.
- `benchmarks/external_symbolic_policy/policy_source/*`: reviewed task context, evidence registry, memo, compiled policy, brief, and matched arms.
- `tests/test_external_symbolic_policy_source.py`: task relevance, evidence match, token balance, and leakage tests.

### Modified Files

- `scripts/external_symbolic_executor.py`: consume the bounded feature library without changing scoring semantics.
- `scripts/build_external_symbolic_suite.py`: accept explicit development/evaluation splits and preserve full private provenance.
- `scripts/prepare_external_symbolic_task.py`: require a passed selection audit for production-size tasks and freeze catalog/audit hashes.
- `scripts/run_external_symbolic_matrix.py`: record production catalog, policy, model, and selection-audit identities in campaign state.
- `scripts/generate_arm_artifacts.py`: enforce evidence-matched free-text/verified token balance.
- `scripts/audit_external_symbolic_run.py`: verify production catalog and policy-source hashes per job.
- `configs/external_symbolic_policy_experiment.json`: name development/evaluation splits and retain existing pilot/paper gates.
- `egab.py`: register catalog audit/calibration commands.
- `pyproject.toml`: package the production schema/config/benchmark policy assets.
- `scripts/check_repository_manifest.py`, `scripts/check_wheel_build.py`: require the new reproducibility assets.
- Existing external-symbolic tests: update expected contracts while retaining test-fixture and smoke behavior.

## Execution Constraints

- All design choices, protocol edits, campaign control, and interpretation are performed under `gpt-5.6` with `xhigh` reasoning.
- DeepScientist and AutoResearch inner jobs use only local Codex `gpt-5.4`; pilot/paper reasoning is medium.
- Implementation and calibration may not inspect scientific arm outcomes. Counted jobs receive no retries, prompt repair, or selective reruns.
- The source target is 28 Feynman plus all 14 admissible Strogatz equations. A rejected Strogatz equation is replaced only from the pre-ranked Feynman reserve list, with the reason preserved.

## Task 1: Add The Production Catalog Contract

**Files:**
- Create: `schemas/external_symbolic_source_catalog.schema.json`
- Create: `scripts/external_symbolic_catalog.py`
- Create: `tests/test_external_symbolic_catalog.py`

- [ ] **Step 1: Write failing schema and semantic-validation tests**

```python
def test_production_catalog_requires_exact_12_30_split(valid_catalog: dict) -> None:
    valid_catalog["problems"][-1]["split"] = "development"
    errors = validate_catalog_payload(valid_catalog, require_production_counts=True)
    assert "expected 12 development and 30 evaluation problems" in errors


def test_catalog_rejects_broad_source_url(valid_catalog: dict) -> None:
    valid_catalog["problems"][0]["source"]["metadata_url"] = "https://github.com/EpistasisLab/pmlb"
    errors = validate_catalog_payload(valid_catalog, require_production_counts=False)
    assert any("metadata_url must pin source_commit and metadata.yaml" in error for error in errors)


def test_catalog_rejects_symbolic_and_behavior_duplicates(valid_catalog: dict) -> None:
    duplicate = copy.deepcopy(valid_catalog["problems"][0])
    duplicate["problem_id"] = "duplicate"
    valid_catalog["problems"].append(duplicate)
    errors = validate_catalog_payload(valid_catalog, require_production_counts=False)
    assert any("duplicate expression_hash" in error for error in errors)
```

- [ ] **Step 2: Run RED and verify missing module/schema failures**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_catalog.py -q
```

Expected: collection fails because `scripts.external_symbolic_catalog` and the production schema do not exist.

- [ ] **Step 3: Implement the catalog API and schema**

Create these public functions and constants:

```python
CATALOG_VERSION = "egab.external_symbolic_source_catalog.v1"
PRODUCTION_COUNTS = {"development": 12, "evaluation": 30}


def load_catalog(path: Path, *, require_production_counts: bool = True) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_catalog_payload(payload, require_production_counts=require_production_counts)
    if errors:
        raise ValueError("invalid external symbolic catalog: " + "; ".join(errors))
    return payload


def validate_catalog_payload(payload: object, *, require_production_counts: bool) -> list[str]:
    """Return stable, sorted schema plus semantic errors."""


def canonical_expression(expression: str, variables: list[str]) -> sympy.Expr:
    """Parse only the frozen arithmetic/unary grammar and canonicalize variable names."""


def expression_hash(expression: str, variables: list[str]) -> str:
    return hashlib.sha256(sympy.srepr(canonical_expression(expression, variables)).encode("utf-8")).hexdigest()


def behavior_fingerprint(expression: str, variables: list[str], domains: dict[str, list[float]]) -> str:
    """Hash rounded outputs on the frozen deterministic probe grid."""
```

The schema must require top-level catalog/source/selection metadata and every field listed in Section 4 of the approved design. Semantic validation must enforce exact blob URLs containing the frozen commit, unique IDs/hashes/fingerprints, nested train/validation/hidden domains, valid HTTPS URLs, license notes, and optional production counts.

- [ ] **Step 4: Run GREEN**

Run the Task 1 test command again. Expected: all catalog tests pass.

- [ ] **Step 5: Commit Task 1**

```powershell
git add schemas/external_symbolic_source_catalog.schema.json scripts/external_symbolic_catalog.py tests/test_external_symbolic_catalog.py
git commit -m "feat: define production symbolic catalog contract"
```

## Task 2: Audit PMLB Sources And Derive Safe Domains

**Files:**
- Create: `scripts/external_symbolic_sources.py`
- Create: `tests/test_external_symbolic_sources.py`
- Create: `tests/fixtures/pmlb_symbolic_subset/`

- [ ] **Step 1: Add failing structured-ingestion tests**

```python
def test_read_pmlb_candidate_pins_metadata_and_data_hashes(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "feynman_I_11_19", EXPECTED_COMMIT)
    assert row["source"]["metadata_url"].endswith(
        f"/blob/{EXPECTED_COMMIT}/datasets/feynman_I_11_19/metadata.yaml"
    )
    assert len(row["source"]["metadata_sha256"]) == 64
    assert row["equation"]["original"] == "A = x1*y1+x2*y2+x3*y3"
    assert row["equation"]["canonical"] == "x0*x1 + x2*x3 + x4*x5"


def test_strogatz_without_declared_ranges_uses_deterministic_robust_domain(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "strogatz_lv1", EXPECTED_COMMIT)
    assert row["sampling"]["domain_source"] == "committed_data_quantile_0.005_0.995"
    assert row["sampling"]["train_domain_fraction"] == 0.6
    assert row["sampling"]["validation_domain_fraction"] == 0.8


def test_unsupported_inverse_trig_is_excluded(pmlb_fixture: Path) -> None:
    result = audit_source_pool(pmlb_fixture, EXPECTED_COMMIT)
    excluded = {row["dataset_name"]: row["reason"] for row in result["excluded"]}
    assert excluded["feynman_I_30_5"] == "unsupported_function:asin"
```

- [ ] **Step 2: Run RED**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_sources.py -q
```

Expected: import failure for `external_symbolic_sources`.

- [ ] **Step 3: Implement structured source ingestion**

Use `yaml.safe_load` for metadata and standard-library `gzip`/`csv` for committed PMLB rows. Implement:

```python
SUPPORTED_SOURCE_FUNCTIONS = {"abs", "cos", "exp", "log", "sin", "sqrt"}
FUNCTION_ALIASES = {"ln": "log", "arcsin": "asin", "arccos": "acos"}


def read_pmlb_candidate(pmlb_root: Path, dataset_name: str, source_commit: str) -> dict[str, Any]:
    """Read one committed metadata/data pair and return a catalog-shaped candidate."""


def derive_domains(metadata: dict[str, Any], data_path: Path, variables: list[str]) -> dict[str, Any]:
    """Use declared ranges or deterministic 0.5/99.5 percentiles, then derive central 60/80/full domains."""


def audit_source_pool(pmlb_root: Path, source_commit: str) -> dict[str, Any]:
    """Audit all feynman_* and strogatz_* directories and retain machine-readable exclusions."""
```

Reject functions outside the frozen grammar, more than four variables, missing target/formula/data, unknown source commit, non-increasing domains, or formulas that cannot be normalized without semantic change. Preserve the original equation and normalization notes.

- [ ] **Step 4: Run GREEN and the real-checkout source count probe**

Run the Task 2 tests, then:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/external_symbolic_sources.py --pmlb-root 'D:\My work\external_benchmarks\pmlb' --source-commit 7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68 --audit-out "$env:TEMP\egab-pmlb-source-audit.json"
```

Expected: exit 0; audit reports 119 Feynman plus 14 Strogatz candidates considered, with every exclusion carrying one stable reason.

- [ ] **Step 5: Commit Task 2**

```powershell
git add scripts/external_symbolic_sources.py tests/test_external_symbolic_sources.py tests/fixtures/pmlb_symbolic_subset
git commit -m "feat: audit PMLB symbolic sources"
```

## Task 3: Extract And Bound The Symbolic Feature Library

**Files:**
- Create: `scripts/symbolic_feature_library.py`
- Create: `tests/test_symbolic_feature_library.py`
- Modify: `scripts/external_symbolic_executor.py`
- Modify: `tests/test_external_symbolic_execution.py`

- [ ] **Step 1: Write failing bounded-feature tests**

```python
def test_polynomial_contains_all_monomials_through_total_degree_three() -> None:
    specs = feature_specs("polynomial", strategy(), ["x0", "x1", "x2"])
    assert "(x0)**2*(x1)" in specs
    assert "(x0)*(x1)*(x2)" in specs
    assert "(x0)**4" not in specs


def test_trigonometric_contains_pairwise_sum_difference_and_product() -> None:
    specs = feature_specs("trigonometric", strategy(), ["x0", "x1"])
    assert {"sin((x0)+(x1))", "sin((x0)-(x1))", "cos((x0)*(x1))"} <= set(specs)


def test_every_family_is_deterministic_unique_and_capped() -> None:
    for family in ALLOWED_FAMILIES:
        first = feature_specs(family, strategy(), ["x0", "x1", "x2", "x3"])
        second = feature_specs(family, strategy(), ["x0", "x1", "x2", "x3"])
        assert first == second
        assert len(first) == len(set(first))
        assert len(first) <= 256
```

- [ ] **Step 2: Run RED**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_symbolic_feature_library.py -q
```

Expected: missing module failure.

- [ ] **Step 3: Implement one focused feature-library API**

```python
MAX_FEATURES = 256
SCALE_GRID = (0.25, 0.5, 1.0, 2.0)


def monomial_specs(variables: list[str], *, max_total_degree: int, allow_negative: bool = False) -> list[str]:
    """Generate canonical exponent tuples in degree/lexical order."""


def unary_inner_specs(variables: list[str]) -> list[str]:
    """Return variables and pairwise sum, difference, and product inners."""


def feature_specs(family: str, row: dict[str, Any], variables: list[str]) -> list[str]:
    """Generate, deduplicate, deterministically order, and cap one family's features."""
```

Move the existing `_feature_specs` behavior into this module, add only the approved bounded classes, and have `external_symbolic_executor.py` import `feature_specs`. Keep expression parsing, fitting, pruning, and scoring unchanged.

- [ ] **Step 4: Run focused GREEN and executor regressions**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_symbolic_feature_library.py tests/test_external_symbolic_execution.py -q
```

Expected: all tests pass and feature caps are stable.

- [ ] **Step 5: Commit Task 3**

```powershell
git add scripts/symbolic_feature_library.py scripts/external_symbolic_executor.py tests/test_symbolic_feature_library.py tests/test_external_symbolic_execution.py
git commit -m "feat: bound symbolic executor feature families"
```

## Task 4: Add Oracle Calibration And Deterministic Selection

**Files:**
- Create: `configs/external_symbolic_catalog_selection.json`
- Create: `scripts/calibrate_external_symbolic_catalog.py`
- Create: `tests/test_external_symbolic_calibration.py`
- Modify: `egab.py`
- Modify: `tests/test_egab_cli.py`

- [ ] **Step 1: Write failing calibration and split tests**

```python
def test_calibration_labels_oracle_and_wrong_family(tmp_path: Path, candidate_catalog: Path) -> None:
    report = calibrate_candidates(candidate_catalog, tmp_path, seed=20260711)
    row = report["candidates"][0]
    assert row["oracle"]["solved"] is True
    assert row["oracle"]["family"] in ALLOWED_FAMILIES
    assert row["plausible_wrong_family"]["solved"] is False


def test_selection_is_deterministic_and_exactly_12_30(calibration_report: dict) -> None:
    first = select_catalog(calibration_report, SELECTION_CONFIG)
    second = select_catalog(calibration_report, SELECTION_CONFIG)
    assert first == second
    assert Counter(row["split"] for row in first["problems"]) == {"development": 12, "evaluation": 30}


def test_selection_fails_instead_of_relaxing_family_gate(calibration_report: dict) -> None:
    calibration_report["candidates"] = [row for row in calibration_report["candidates"] if row["oracle"]["family"] == "linear"]
    with pytest.raises(ValueError, match="at least four executor families"):
        select_catalog(calibration_report, SELECTION_CONFIG)
```

- [ ] **Step 2: Run RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_calibration.py tests/test_egab_cli.py -q
```

Expected: missing calibration module and CLI command failures.

- [ ] **Step 3: Implement calibration presets, gates, and CLI**

```python
ORACLE_PRESETS = (
    preset("linear", "additive", ["identity"]),
    preset("polynomial", "additive", ["identity"]),
    preset("product", "multiplicative", ["identity"]),
    preset("ratio", "separable_ratio", ["identity"]),
    preset("rational", "separable_ratio", ["identity"]),
    preset("exp_log", "composed_unary", ["exp", "log", "sqrt"]),
    preset("trigonometric", "composed_unary", ["sin", "cos"]),
    preset("separable", "separable_product", ["sqrt", "log", "sin", "cos"]),
    preset("ode_polynomial", "low_order_dynamics", ["identity"]),
)


def calibrate_candidates(source_audit: Path, work_root: Path, *, seed: int) -> dict[str, Any]:
    """Build temporary suites, run every frozen preset, and retain hidden NMSE/complexity/runtime."""


def select_catalog(calibration: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Apply frozen gates, ranked reserves, balance, duplicate, and stable split rules."""
```

The selection config must encode all numeric gates from Sections 5, 6, and 9 of the approved design. Register `symbolic-catalog-audit` and `symbolic-catalog-calibrate` in `egab.py`.

The generic fallback used by calibration and malformed-strategy execution is the frozen three-term `polynomial` additive preset from the design, not raw-feature linear regression.

Use this exact config shape and thresholds:

```json
{
  "contract_version": "egab.external_symbolic_selection.v1",
  "source_commit": "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68",
  "seed": 20260711,
  "target_counts": {"development": 12, "evaluation": 30, "feynman": 28, "strogatz": 14},
  "sampling": {"train_rows": 96, "validation_rows": 96, "hidden_rows": 192, "target_noise": 0.0},
  "limits": {"max_variables": 4, "max_ast_complexity": 120, "max_features": 256, "max_terms": 8},
  "runtime_seconds": {"all_42_max": 30.0, "problem_median_max": 0.5, "problem_max": 2.0},
  "calibration": {
    "solve_nmse_max": 1e-6,
    "generic_fallback_solved_rate_min": 0.10,
    "generic_fallback_solved_rate_max": 0.30,
    "single_fixed_family_solved_rate_max": 0.70,
    "minimum_oracle_families": 4,
    "minimum_problems_per_oracle_family": 5,
    "family_discriminative_rate_min": 0.60
  },
  "balance": {"maximum_split_percentage_point_gap": 15.0}
}
```

- [ ] **Step 4: Run GREEN**

Run the Task 4 test command again. Expected: all focused tests pass.

- [ ] **Step 5: Commit Task 4**

```powershell
git add configs/external_symbolic_catalog_selection.json scripts/calibrate_external_symbolic_catalog.py tests/test_external_symbolic_calibration.py egab.py tests/test_egab_cli.py
git commit -m "feat: calibrate and select symbolic catalog"
```

## Task 5: Generate And Freeze The 42-Problem Catalog

**Files:**
- Create: `benchmarks/external_symbolic_policy/source_catalog.json`
- Create: `benchmarks/external_symbolic_policy/selection_audit.json`
- Create: `benchmarks/external_symbolic_policy/source_manifest.json`

- [ ] **Step 1: Verify the exact source checkout before generation**

```powershell
git -C 'D:\My work\external_benchmarks\pmlb' status --short
git -C 'D:\My work\external_benchmarks\pmlb' rev-parse HEAD
git -C 'D:\My work\external_benchmarks\pmlb' remote get-url origin
```

Expected: clean status, commit `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68`, origin `https://github.com/EpistasisLab/pmlb.git`.

- [ ] **Step 2: Generate into a fresh temporary directory**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/external_symbolic_sources.py --pmlb-root 'D:\My work\external_benchmarks\pmlb' --source-commit 7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68 --audit-out "$env:TEMP\egab-source-audit.json"
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/calibrate_external_symbolic_catalog.py --source-audit "$env:TEMP\egab-source-audit.json" --selection-config configs/external_symbolic_catalog_selection.json --work-root "$env:TEMP\egab-catalog-calibration" --catalog-out "$env:TEMP\source_catalog.json" --audit-out "$env:TEMP\selection_audit.json" --manifest-out "$env:TEMP\source_manifest.json"
```

Expected: exit 0 and a passed audit with exactly 12 development plus 30 evaluation rows.

- [ ] **Step 3: Inspect every gate before promoting generated files**

```powershell
$a = Get-Content -Raw "$env:TEMP\selection_audit.json" | ConvertFrom-Json
$a.status
$a.gates | Format-List
$a.split_summary | Format-List
$a.exclusions | Group-Object reason | Select-Object Name,Count
```

Expected: `status=passed`; all gate booleans true; no unrecorded replacement; runtime and balance limits satisfied. If not, stop and return to the failing implementation task. Do not weaken config thresholds after seeing candidate outcomes.

- [ ] **Step 4: Promote generated artifacts with an exact byte copy**

```powershell
New-Item -ItemType Directory -Force benchmarks\external_symbolic_policy | Out-Null
Copy-Item -LiteralPath "$env:TEMP\source_catalog.json" -Destination benchmarks\external_symbolic_policy\source_catalog.json
Copy-Item -LiteralPath "$env:TEMP\selection_audit.json" -Destination benchmarks\external_symbolic_policy\selection_audit.json
Copy-Item -LiteralPath "$env:TEMP\source_manifest.json" -Destination benchmarks\external_symbolic_policy\source_manifest.json
```

- [ ] **Step 5: Validate the promoted bytes and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_catalog.py tests/test_external_symbolic_sources.py tests/test_external_symbolic_calibration.py -q
git add benchmarks/external_symbolic_policy/source_catalog.json benchmarks/external_symbolic_policy/selection_audit.json benchmarks/external_symbolic_policy/source_manifest.json
git commit -m "data: freeze source-linked symbolic catalog"
```

## Task 6: Build Explicit Development And Evaluation Suites

**Files:**
- Modify: `scripts/build_external_symbolic_suite.py`
- Modify: `tests/test_external_symbolic_suite.py`
- Modify: `tests/fixtures/external_symbolic_source_catalog.json`

- [ ] **Step 1: Write failing explicit-split and provenance tests**

```python
def test_production_catalog_uses_explicit_split_without_random_reassignment(tmp_path: Path) -> None:
    build_suites(PRODUCTION_FIXTURE, tmp_path, pilot_count=12, paper_count=30, seed=999)
    audit = read_json(tmp_path / "private" / "suite_audit.json")
    assert audit["development_problem_ids"] == EXPECTED_DEVELOPMENT_IDS
    assert audit["evaluation_problem_ids"] == EXPECTED_EVALUATION_IDS


def test_private_metadata_preserves_exact_source_contract(tmp_path: Path) -> None:
    build_suites(PRODUCTION_FIXTURE, tmp_path, pilot_count=12, paper_count=30, seed=20260711)
    metadata = read_json(tmp_path / "pilot/private/problems/p000/source_metadata.json")
    assert metadata["source"]["source_commit"] == EXPECTED_COMMIT
    assert metadata["source"]["metadata_url"].endswith("metadata.yaml")
    assert metadata["license"]["redistribution_note"]


def test_public_suite_still_contains_no_provenance_or_formula_fields(tmp_path: Path) -> None:
    build_suites(PRODUCTION_FIXTURE, tmp_path, pilot_count=12, paper_count=30, seed=20260711)
    public = "\n".join(path.read_text(encoding="utf-8") for path in (tmp_path / "paper/public").rglob("*") if path.is_file())
    for forbidden in ["pmlb", "feynman", "strogatz", "metadata.yaml", "canonical_expression", "oracle_family"]:
        assert forbidden.lower() not in public.lower()
```

- [ ] **Step 2: Run RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_suite.py -q
```

Expected: failures show the builder still chooses rows by random category round-robin and drops production provenance.

- [ ] **Step 3: Add v1 production behavior while retaining test-fixture compatibility**

```python
def split_catalog_rows(payload: dict[str, Any], rows: list[dict[str, Any]], pilot_count: int, paper_count: int, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if payload.get("catalog_version") == "egab.external_symbolic_source_catalog.v1":
        development = [copy.deepcopy(row) for row in rows if row["split"] == "development"]
        evaluation = [copy.deepcopy(row) for row in rows if row["split"] == "evaluation"]
        if (len(development), len(evaluation)) != (pilot_count, paper_count):
            raise ValueError("explicit catalog split does not match requested counts")
        return development, evaluation
    return choose_disjoint(rows, pilot_count, paper_count, seed)
```

Keep suite directory names `pilot` and `paper` for runner compatibility, but record semantic aliases `development` and `evaluation` in private audits and task context.

- [ ] **Step 4: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_suite.py tests/test_external_symbolic_execution.py -q
git add scripts/build_external_symbolic_suite.py tests/test_external_symbolic_suite.py tests/fixtures/external_symbolic_source_catalog.json
git commit -m "feat: build explicit symbolic benchmark splits"
```

## Task 7: Require Calibration Evidence In Production Task Packages

**Files:**
- Modify: `scripts/prepare_external_symbolic_task.py`
- Modify: `tests/test_external_symbolic_task_package.py`
- Modify: `templates/external_symbolic_discovery/task_context.json`

- [ ] **Step 1: Write failing production-gate tests**

```python
def test_prepare_production_task_requires_passed_selection_audit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="passed selection audit"):
        prepare_task(PRODUCTION_CATALOG, tmp_path, policy_source=POLICY_SOURCE, selection_audit=None)


def test_prepare_task_freezes_catalog_and_selection_hashes(tmp_path: Path) -> None:
    result = prepare_task(
        PRODUCTION_CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        selection_audit=PASSED_SELECTION_AUDIT,
    )
    provenance = read_json(Path(result["task_root"]) / "benchmark_provenance.json")
    assert provenance["catalog_sha256"] == sha256(PRODUCTION_CATALOG)
    assert provenance["selection_audit_sha256"] == sha256(PASSED_SELECTION_AUDIT)
    assert provenance["source_commit"] == EXPECTED_COMMIT
```

- [ ] **Step 2: Run RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_task_package.py -q
```

Expected: `prepare_task` has no selection-audit contract and writes no benchmark provenance.

- [ ] **Step 3: Implement the production gate**

Add `selection_audit: Path | None = None` to `prepare_task` and a matching required-for-production CLI option `--selection-audit`. Require and validate it only when the source catalog is production v1 or requested counts are 12/30. Write `benchmark_provenance.json` before frozen hashes and include it in the returned payload. Update task context to name development/evaluation aliases without exposing formulas.

- [ ] **Step 4: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py -q
git add scripts/prepare_external_symbolic_task.py tests/test_external_symbolic_task_package.py templates/external_symbolic_discovery/task_context.json
git commit -m "feat: gate symbolic packages on calibration audit"
```

## Task 8: Build A Task-Relevant Evidence-Matched EGAB Policy

**Files:**
- Create: `benchmarks/external_symbolic_policy/policy_source/task_context.json`
- Create: `benchmarks/external_symbolic_policy/policy_source/evidence_registry.json`
- Create: `benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md`
- Create: `benchmarks/external_symbolic_policy/policy_source/literature_status.md`
- Create: `benchmarks/external_symbolic_policy/policy_source/rejected_sources.json`
- Generate: `benchmarks/external_symbolic_policy/policy_source/policy_ir.json`
- Generate: `benchmarks/external_symbolic_policy/policy_source/agent_brief.md`
- Generate: `benchmarks/external_symbolic_policy/policy_source/arm_artifacts/`
- Create: `tests/test_external_symbolic_policy_source.py`
- Modify: `scripts/generate_arm_artifacts.py`
- Modify: `scripts/verify_policy_ir_artifacts.py`

- [ ] **Step 1: Write failing policy relevance and matching tests**

```python
def test_symbolic_policy_uses_primary_non_lm_evidence() -> None:
    registry = read_json(POLICY_SOURCE / "evidence_registry.json")
    ids = {row["evidence_id"] for row in registry}
    assert {"E_AIF_2019", "E_SINDY_2016", "E_SRBENCH_2021"} <= ids
    assert all(row["source_url"].startswith(("https://arxiv.org/", "https://doi.org/")) for row in registry)


def test_policy_contains_diagnostic_family_routes_and_public_feedback_pivots() -> None:
    policy = read_json(POLICY_SOURCE / "policy_ir.json")
    route_text = json.dumps(policy["route_clusters"]).lower()
    for term in ["polynomial", "ratio", "trigonometric", "separable", "public validation"]:
        assert term in route_text


def test_free_text_and_verified_arms_match_evidence_and_tokens() -> None:
    free = read_json(POLICY_SOURCE / "arm_artifacts/FREE_TEXT_BRIEF/mount_manifest.json")
    verified = read_json(POLICY_SOURCE / "arm_artifacts/VERIFIED_POLICY_BRIEF/mount_manifest.json")
    assert free["evidence_fingerprint"] == verified["evidence_fingerprint"]
    assert abs(free["token_count"] - verified["token_count"]) / verified["token_count"] <= 0.05


def test_policy_source_contains_no_selected_equation_or_dataset_identity() -> None:
    text = all_policy_text(POLICY_SOURCE).lower()
    catalog = read_json(PRODUCTION_CATALOG)
    for row in catalog["problems"]:
        assert row["source"]["dataset_name"].lower() not in text
        assert row["equation"]["canonical"].lower() not in text
```

- [ ] **Step 2: Run RED**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_policy_source.py -q
```

Expected: policy-source directory is absent and token-count fields are not enforced.

- [ ] **Step 3: Create the reviewed evidence package**

Use only these predeclared primary anchors:

- `E_AIF_2019`: `https://arxiv.org/abs/1905.11481`, separability/symmetry/compositional search.
- `E_SINDY_2016`: `https://doi.org/10.1073/pnas.1517384113`, sparse bounded libraries for low-order dynamics.
- `E_SRBENCH_2021`: `https://arxiv.org/abs/2107.14351`, benchmark diversity and generalization limits.

The reviewed memo must contain the exact sections consumed by `compile_reviewed_memo_to_brief.py`: `Task objective`, `Recommended route candidates`, `Route evidence`, `Failure-mode evidence`, and `Claim-boundary evidence`. Routes map observable public-data/residual patterns to frozen executor families and specify round-2 pivots from public validation feedback. Mark `literature_status.md` as reviewed because the user approved this design and source set.

- [ ] **Step 4: Add token matching to arm generation and verification**

```python
def approximate_token_count(text: str) -> int:
    return len(re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE))


def assert_matched_arm_tokens(free_text: str, verified_text: str, tolerance: float = 0.05) -> tuple[int, int]:
    free_count = approximate_token_count(free_text)
    verified_count = approximate_token_count(verified_text)
    if verified_count == 0 or abs(free_count - verified_count) / verified_count > tolerance:
        raise ValueError("FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF token counts differ by more than 5%")
    return free_count, verified_count
```

Store counts in both mount manifests. Match length by removing duplicated prose from the longer rendering, never by adding new evidence or route instructions to one arm.

- [ ] **Step 5: Compile, verify, generate arms, and run GREEN**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/compile_reviewed_memo_to_brief.py benchmarks/external_symbolic_policy/policy_source --memo reviewed_memo_v2.md --overwrite
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/generate_arm_artifacts.py benchmarks/external_symbolic_policy/policy_source benchmarks/external_symbolic_policy/policy_source/arm_artifacts --overwrite
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/verify_policy_ir_artifacts.py benchmarks/external_symbolic_policy/policy_source
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_policy_source.py tests/test_arm_artifact_generator.py tests/test_verify_policy_ir_artifacts.py -q
```

Expected: verifier and all tests pass; evidence fingerprints match; token difference is at most 5%; no dataset/formula leakage exists.

- [ ] **Step 6: Commit Task 8**

```powershell
git add benchmarks/external_symbolic_policy/policy_source scripts/generate_arm_artifacts.py scripts/verify_policy_ir_artifacts.py tests/test_external_symbolic_policy_source.py tests/test_arm_artifact_generator.py tests/test_verify_policy_ir_artifacts.py
git commit -m "feat: add symbolic discovery policy source"
```

## Task 9: Freeze Catalog And Policy Identity In Every Campaign

**Files:**
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`
- Modify: `configs/external_symbolic_policy_experiment.json`

- [ ] **Step 1: Write failing campaign identity tests**

```python
def test_campaign_state_records_benchmark_and_policy_identity(tmp_path: Path) -> None:
    identity = campaign_identity(PRODUCTION_TASK_ROOT)
    state = _initial_state(planned_jobs("pilot"), identity)
    assert state["benchmark_identity"] == {
        "catalog_sha256": sha256(PRODUCTION_CATALOG),
        "selection_audit_sha256": sha256(SELECTION_AUDIT),
        "source_commit": EXPECTED_COMMIT,
    }
    assert len(state["policy_source_sha256"]) == 64


def test_audit_rejects_job_with_mismatched_catalog_hash(tmp_path: Path) -> None:
    job = complete_job_fixture(tmp_path)
    job["run_contract"]["benchmark_identity"]["catalog_sha256"] = "0" * 64
    report = audit_run(job["root"])
    assert "catalog hash differs from campaign state" in report["errors"]
```

- [ ] **Step 2: Run RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q
```

Expected: campaign state and audit contain no production benchmark identity contract.

- [ ] **Step 3: Implement immutable campaign identity propagation**

Add `campaign_identity(task_root: Path) -> dict[str, Any]` and pass its result into `_initial_state(jobs, identity)`. Propagate `benchmark_identity` and `policy_source_sha256` through planned jobs, run contracts, campaign state, and aggregate audit. Compare every job to campaign state and task-package `benchmark_provenance.json`. Rename config descriptions to development/evaluation while preserving CLI suite values `pilot`/`paper`.

- [ ] **Step 4: Run GREEN and commit**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py tests/test_external_symbolic_protocol.py -q
git add scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py configs/external_symbolic_policy_experiment.json
git commit -m "feat: freeze symbolic campaign identities"
```

## Task 10: Package Reproducibility Assets And Run Full Verification

**Files:**
- Modify: `pyproject.toml`
- Modify: `scripts/check_repository_manifest.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `docs/repository-map.md`
- Modify: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Write failing manifest/wheel assertions**

Require the production schema, selection config, source catalog, selection audit, source manifest, and policy-source core artifacts in repository and wheel checks.

- [ ] **Step 2: Run RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_repository_manifest.py tests/test_wheel_build.py -q
```

Expected: new reproducibility assets are not yet required or packaged.

- [ ] **Step 3: Update package data and documentation**

Add `dependencies = ["PyYAML>=6,<7"]` under `[project]`, plus data-file entries for `benchmarks/external_symbolic_policy/*.json` and policy-source `.json`/`.md` files. Document each new script and the distinction between smoke fixtures, development catalog, and untouched evaluation catalog. Append catalog commit/hash/calibration status to the experiment record without claiming an EGAB effect.

- [ ] **Step 4: Run focused and full verification**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests/test_external_symbolic_catalog.py tests/test_external_symbolic_sources.py tests/test_symbolic_feature_library.py tests/test_external_symbolic_calibration.py tests/test_external_symbolic_suite.py tests/test_external_symbolic_execution.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_policy_source.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/check_repository_manifest.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/check_wheel_build.py
```

Expected: focused tests all pass; full suite has no failures beyond the previously documented 13 Windows/POSIX assumptions; repository and wheel checks pass.

- [ ] **Step 5: Commit Task 10**

```powershell
git add pyproject.toml scripts/check_repository_manifest.py scripts/check_wheel_build.py tests/test_repository_manifest.py tests/test_wheel_build.py docs/repository-map.md docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: freeze symbolic benchmark reproducibility assets"
```

## Task 11: Regenerate And Audit The Production Task Package

**Files:**
- Output only: `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v2\external_symbolic_task`

- [ ] **Step 1: Require a clean committed execution tree**

```powershell
git status --short
git rev-parse HEAD
```

Expected: clean status; record HEAD in the experiment log.

- [ ] **Step 2: Prepare into a new root**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts/prepare_external_symbolic_task.py --source-catalog benchmarks/external_symbolic_policy/source_catalog.json --selection-audit benchmarks/external_symbolic_policy/selection_audit.json --output-root 'D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v2' --policy-source benchmarks/external_symbolic_policy/policy_source --seed 20260711 --pilot-count 12 --paper-count 30
```

Expected: exit 0, 12/30 split, passed policy verification, and a new frozen hash manifest. Never overwrite the smoke task package.

- [ ] **Step 3: Verify package hashes, leakage, and deterministic calibration identity**

Run task-package verification, a matrix dry run, and campaign audit in no-launch mode. Confirm 42 source rows, all frozen hashes, zero public provenance strings, exact `gpt-5.4` execution contract, and the committed catalog/policy hashes.

- [ ] **Step 4: Record package hashes and commit the experiment record**

Update `docs/experiments/external-symbolic-policy-20260711.md` with the new task-root path, execution commit, catalog/audit/policy/package SHA-256 values, and explicit statement that no scientific job has run yet.

## Task 12: Run The Counted Development Pilot And Decide

**Files:**
- Output only: a new immutable pilot root under `D:\My work\egab_runs\external_symbolic_policy_20260711\pilot_c1`
- Modify after completion: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Freeze the eight planned jobs before launch**

Generate exactly `2 frameworks x 2 arms x 1 repetition x 2 rounds = 8` jobs for `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`. Persist planned-job and campaign-state hashes before any inner model call.

- [ ] **Step 2: Execute sequentially with the fixed local Codex contract**

Use Codex CLI 0.130.0, local execution home `D:\My work\ds_local_codex_home\codex_execution_gpt54_c0130`, `gpt-5.4`, medium reasoning, plugins disabled, direct MCP mode, request/stream retries `2`, stream idle timeout `30s`, and the existing completion-aware DeepScientist shutdown. Do not retry or repair any cell.

- [ ] **Step 3: Audit before analysis**

Run the campaign auditor and require all eight per-job audits, frozen hashes, exact model metadata, zero hidden/sibling access, and immutable benchmark/policy identities. Preserve malformed/time-out jobs as counted outcomes.

- [ ] **Step 4: Analyze only if the audit is valid**

Compute paired two-round solved-count AUC, round-2 solved difference, framework-specific effects, invalid counts, wall time, and token cost. Do not use paper-run inference or claim paper evidence from this development set.

- [ ] **Step 5: Apply the predeclared go/no-go gate**

Record each gate exactly as configured: 8 completed jobs, at least two extra solved by round 2, at least 25% relative AUC improvement, nonnegative second-framework effect, no invalid increase, median round at most 120 seconds, and zero access/model violations. A failed gate stops the paper campaign and routes to failure analysis; it does not trigger selective reruns.

- [ ] **Step 6: Commit the durable pilot record**

Update the experiment document with audit/analysis hashes, counts, gate result, limitations, and the next decision. Commit documentation only after fresh verification of the recorded files.

## Final Verification Checklist

- [ ] Production catalog has exactly 42 distinct source-linked problems and an explicit 12/30 split.
- [ ] Every exact source URL, commit, source hash, paper link, license note, domain, and sampling rule is present.
- [ ] Every selected problem passes oracle, wrong-family, duplicate, runtime, and finite-value calibration.
- [ ] Public task files contain no provenance, formulas, labels, oracle metadata, or arm contamination.
- [ ] Scientific policy is task-relevant and contains no selected problem identity.
- [ ] Free-text and verified arms have equal evidence fingerprints and token counts within 5%.
- [ ] Focused tests, repository manifest, wheel check, and full suite are freshly verified.
- [ ] Production task package is generated from a clean commit into a new directory and all hashes verify.
- [ ] Counted pilot uses only local `gpt-5.4` inner execution and receives no retries or prompt repair.
- [ ] Pilot interpretation and paper launch follow only the predeclared gate.
