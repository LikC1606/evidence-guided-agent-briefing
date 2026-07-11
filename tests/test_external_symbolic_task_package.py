import csv
import hashlib
import json
from pathlib import Path

import pytest

from scripts.prepare_external_symbolic_task import prepare_task
from tests.test_verify_policy_ir_artifacts import write_valid_v2_bundle


ROOT = Path(__file__).resolve().parents[1]
CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"
POLICY_SOURCE = ROOT / "examples" / "minimal" / "task"
PRODUCTION_CATALOG = ROOT / "benchmarks" / "external_symbolic_policy" / "source_catalog.json"
PASSED_SELECTION_AUDIT = ROOT / "benchmarks" / "external_symbolic_policy" / "selection_audit.json"
EXPECTED_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_valid_v3_bundle(root: Path, *, adapter_id: str = "external_symbolic.strategy-tags.v1") -> Path:
    policy_source = write_valid_v2_bundle(root)
    (policy_source / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n- E001: reviewed source.\n", encoding="utf-8"
    )
    policy_path = policy_source / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["contract_version"] = "egab.policy_ir.v3"
    policy["route_clusters"][0]["action_constraints"] = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": adapter_id,
        "require_any": ["kind:a"],
        "require_all": ["budget:small"],
        "forbid": [],
        "exception_required_for_any": [],
    }
    policy_path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    return policy_source


def test_prepare_production_task_requires_passed_selection_audit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="passed selection audit"):
        prepare_task(PRODUCTION_CATALOG, tmp_path, policy_source=POLICY_SOURCE, selection_audit=None)

    assert not (tmp_path / "external_symbolic_task").exists()


def test_prepare_task_freezes_catalog_and_selection_hashes(tmp_path: Path) -> None:
    result = prepare_task(
        PRODUCTION_CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        selection_audit=PASSED_SELECTION_AUDIT,
    )

    provenance = json.loads(
        (Path(result["task_root"]) / "benchmark_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance["catalog_sha256"] == sha256(PRODUCTION_CATALOG)
    assert provenance["selection_audit_sha256"] == sha256(PASSED_SELECTION_AUDIT)
    assert provenance["source_commit"] == EXPECTED_COMMIT
    assert provenance["selection_status"] == "passed"


def test_prepare_task_builds_canonical_isolated_arms(tmp_path: Path) -> None:
    result = prepare_task(
        CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(result["task_root"])

    no_brief = task_root / "arm_artifacts" / "NO_BRIEF"
    free_text = task_root / "arm_artifacts" / "FREE_TEXT_BRIEF"
    verified = task_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF"
    assert (no_brief / "empty_artifact_declaration.json").is_file()
    assert not (no_brief / "agent_brief.md").exists()
    assert (free_text / "free_text_brief.md").is_file()
    assert not (free_text / "policy_ir.json").exists()
    assert (verified / "agent_brief.md").is_file()
    assert (verified / "policy_ir.json").is_file()

    free_manifest = json.loads((free_text / "mount_manifest.json").read_text(encoding="utf-8"))
    verified_manifest = json.loads((verified / "mount_manifest.json").read_text(encoding="utf-8"))
    assert free_manifest["evidence_fingerprint"] == verified_manifest["evidence_fingerprint"]
    hashes = list(csv.DictReader((task_root / "arm_artifacts" / "artifact_hashes.csv").open(encoding="utf-8")))
    assert [row["arm"] for row in hashes] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    context = json.loads((task_root / "task_context.json").read_text(encoding="utf-8"))
    assert context["allowed_edits"] == ["strategy.json"]
    assert context["suite_problem_counts"] == {"pilot": 3, "paper": 6}
    assert result["verification_status"] == "ok"


def test_prepare_task_copies_frozen_runtime_and_hashes_every_file(tmp_path: Path) -> None:
    result = prepare_task(
        CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(result["task_root"])
    expected_runtime = {
        "external_symbolic_executor.py",
        "external_symbolic_scorer.py",
        "build_symbolic_public_feedback.py",
        "symbolic_feature_library.py",
        "symbolic_strategy_contract.py",
    }
    assert expected_runtime == {
        path.name for path in (task_root / "frozen" / "scripts").glob("*.py") if path.name != "__init__.py"
    }
    pilot_starter = json.loads((task_root / "starter_strategy.json").read_text(encoding="utf-8"))
    paper_starter = json.loads((task_root / "starter_strategy_paper.json").read_text(encoding="utf-8"))
    assert len(pilot_starter["formula_strategies"]) == 3
    assert len(paper_starter["formula_strategies"]) == 6

    hash_path = task_root / "frozen_artifact_hashes.csv"
    rows = list(csv.DictReader(hash_path.open(encoding="utf-8")))
    actual_files = {
        path.relative_to(task_root).as_posix()
        for path in task_root.rglob("*")
        if path.is_file() and path != hash_path
    }
    assert {row["path"] for row in rows} == actual_files
    for row in rows:
        assert hashlib.sha256((task_root / row["path"]).read_bytes()).hexdigest() == row["sha256"]


def test_prepare_task_publishes_complete_strategy_schema(tmp_path: Path) -> None:
    result = prepare_task(
        CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )

    program = (Path(result["task_root"]) / "program.md").read_text(encoding="utf-8")

    assert "identity`, `sqrt`, `log`, `exp`, `sin`, `cos`, and `abs" in program
    assert "Squares and cubes are generated by the `polynomial` family" in program
    assert "`max_terms` must be an integer from 1 through 8" in program
    assert "two distinct variable names such as `[\"x0\", \"x1\"]`" in program


def test_prepare_task_rejects_incomplete_policy_source(tmp_path: Path) -> None:
    policy_source = tmp_path / "incomplete"
    policy_source.mkdir()
    (policy_source / "evidence_registry.json").write_text("[]\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="reviewed_memo_v2.md"):
        prepare_task(
            CATALOG,
            tmp_path / "output",
            policy_source=policy_source,
            seed=20260711,
            pilot_count=3,
            paper_count=6,
        )


def test_prepare_task_freezes_v2_contract_hashes_without_changing_v1_path(
    tmp_path: Path,
) -> None:
    policy_source = write_valid_v2_bundle(tmp_path / "policy_v2")
    (policy_source / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n- E001: reviewed source.\n", encoding="utf-8"
    )

    result = prepare_task(
        CATALOG,
        tmp_path / "output",
        policy_source=policy_source,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )

    task_root = Path(result["task_root"])
    policy_schema = task_root / "frozen" / "schemas" / "policy_ir.v2.schema.json"
    trace_schema = task_root / "frozen" / "schemas" / "decision_trace.schema.json"
    assert policy_schema.is_file()
    assert trace_schema.is_file()
    manifest = json.loads(
        (task_root / "policy_source_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["contract_version"] == "egab.symbolic_policy_source_manifest.v2"
    assert manifest["policy_contract_version"] == "egab.policy_ir.v2"
    assert manifest["policy_ir_schema_sha256"] == sha256(policy_schema)
    assert manifest["decision_trace_schema_sha256"] == sha256(trace_schema)


def test_prepare_task_freezes_opt_in_v3_action_binding_contract(tmp_path: Path) -> None:
    policy_source = write_valid_v2_bundle(tmp_path / "policy_v2")
    (policy_source / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n- E001: reviewed source.\n", encoding="utf-8"
    )

    result = prepare_task(
        CATALOG,
        tmp_path / "output",
        policy_source=policy_source,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
        action_binding=True,
    )

    task_root = Path(result["task_root"])
    trace_schema = (
        task_root / "frozen" / "schemas" / "decision_trace.v2.schema.json"
    )
    manifest = json.loads(
        (task_root / "policy_source_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["contract_version"] == "egab.symbolic_policy_source_manifest.v3"
    assert manifest["decision_trace_contract_version"] == "egab.decision_trace.v2"
    assert manifest["action_binding_contract_version"] == "egab.action_binding.v1"
    assert manifest["action_binding_adapter_id"] == "external_symbolic.strategy-row.v1"
    assert manifest["action_binding_source_artifact"] == "strategy.json"
    assert manifest["decision_trace_schema_sha256"] == sha256(trace_schema)
    assert {
        "action_binding.py",
        "symbolic_action_binding.py",
    }.issubset(
        {path.name for path in (task_root / "frozen" / "scripts").glob("*.py")}
    )
    frozen_rows = list(
        csv.DictReader((task_root / "frozen_artifact_hashes.csv").open(encoding="utf-8"))
    )
    frozen_paths = {row["path"] for row in frozen_rows}
    assert "frozen/scripts/action_binding.py" in frozen_paths
    assert "frozen/scripts/symbolic_action_binding.py" in frozen_paths
    assert "frozen/schemas/decision_trace.v2.schema.json" in frozen_paths


def test_prepare_task_freezes_opt_in_v4_route_action_contract(tmp_path: Path) -> None:
    policy_source = write_valid_v3_bundle(tmp_path / "policy_v3")

    result = prepare_task(
        CATALOG,
        tmp_path / "output",
        policy_source=policy_source,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
        route_action_policy=True,
    )

    task_root = Path(result["task_root"])
    manifest = json.loads(
        (task_root / "policy_source_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["contract_version"] == "egab.symbolic_policy_source_manifest.v4"
    assert manifest["policy_contract_version"] == "egab.policy_ir.v3"
    assert manifest["decision_trace_contract_version"] == "egab.decision_trace.v2"
    assert manifest["action_binding_contract_version"] == "egab.action_binding.v1"
    assert manifest["route_action_contract_version"] == "egab.route_action_constraints.v1"
    assert manifest["route_action_adapter_id"] == "external_symbolic.strategy-tags.v1"
    assert manifest["route_action_source_artifact"] == "strategy.json"
    verified_mount = json.loads(
        (
            task_root
            / "arm_artifacts"
            / "VERIFIED_POLICY_BRIEF"
            / "mount_manifest.json"
        ).read_text(encoding="utf-8")
    )
    assert verified_mount["policy_contract_version"] == "egab.policy_ir.v3"
    assert verified_mount["decision_trace_contract_version"] == (
        "egab.decision_trace.v2"
    )

    frozen_rows = list(
        csv.DictReader((task_root / "frozen_artifact_hashes.csv").open(encoding="utf-8"))
    )
    frozen_paths = {row["path"] for row in frozen_rows}
    assert {
        "frozen/scripts/action_binding.py",
        "frozen/scripts/route_action_constraints.py",
        "frozen/scripts/symbolic_action_binding.py",
        "frozen/scripts/symbolic_route_action.py",
        "frozen/schemas/decision_trace.v2.schema.json",
        "frozen/schemas/policy_ir.v3.schema.json",
    } <= frozen_paths


def test_prepare_task_rejects_v4_policy_with_changed_route_adapter(tmp_path: Path) -> None:
    policy_source = write_valid_v3_bundle(
        tmp_path / "policy_v3", adapter_id="changed.adapter.v1"
    )

    with pytest.raises(ValueError, match="route-action adapter"):
        prepare_task(
            CATALOG,
            tmp_path / "output",
            policy_source=policy_source,
            seed=20260711,
            pilot_count=3,
            paper_count=6,
            route_action_policy=True,
        )
