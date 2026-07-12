import hashlib
import json
import stat
from pathlib import Path

import pytest

import scripts.task_prior_adapters as adapters
from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_prior_arm_artifacts import (
    generate_bayesian_prior_arms,
    generate_prior_arms,
    generate_theory_aligned_prior_arms,
)
from scripts.task_prior_adapters import (
    BAYESIAN_STARTUP_INSTRUCTION,
    COMMON_STARTUP_INSTRUCTION,
    EVIDENCE_ONLY_STARTUP_INSTRUCTION,
    mount_prior_arm,
    validate_prior_use_trace,
)
from scripts.validate_egab_contracts import validate_prior_use_trace_artifact
from test_task_prior_freeze import make_bayesian_task_prior, make_task_prior


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def make_arms(tmp_path: Path) -> Path:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    arm_root = tmp_path / "arms"
    generate_prior_arms(task_prior, arm_root)
    return arm_root


def make_bayesian_arms(tmp_path: Path) -> Path:
    task_prior = make_bayesian_task_prior(tmp_path / "task_prior", theory_aligned=True)
    freeze_task_prior(task_prior)
    arm_root = tmp_path / "arms"
    generate_theory_aligned_prior_arms(task_prior, arm_root, permutation_seed=7)
    return arm_root


def test_frameworks_mount_byte_identical_read_only_core_content(tmp_path: Path) -> None:
    arm_root = make_arms(tmp_path) / "SOFT_PRIOR"
    ds = mount_prior_arm(arm_root, tmp_path / "ds", framework="deepscientist")
    ar = mount_prior_arm(arm_root, tmp_path / "ar", framework="autoresearch")
    ds_root = Path(ds["mount_root"])
    ar_root = Path(ar["mount_root"])
    assert tree_hash(ds_root) == tree_hash(ar_root)
    assert ds["startup_instruction"] == ar["startup_instruction"] == COMMON_STARTUP_INSTRUCTION
    assert ds["artifact_bundle_sha256"] == ar["artifact_bundle_sha256"]
    assert all(
        path.stat().st_mode & stat.S_IWRITE == 0
        for path in ds_root.rglob("*")
        if path.is_file()
    )


def test_evidence_only_mount_has_no_prior_and_uses_neutral_instruction(tmp_path: Path) -> None:
    arm_root = make_arms(tmp_path) / "EVIDENCE_ONLY"
    mounted = mount_prior_arm(arm_root, tmp_path / "workspace", framework="deepscientist")
    mount_root = Path(mounted["mount_root"])
    assert mounted["startup_instruction"] == EVIDENCE_ONLY_STARTUP_INSTRUCTION
    assert not (mount_root / "prior.md").exists()
    assert not (mount_root / "prior.json").exists()


@pytest.mark.parametrize("arm", ["UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"])
def test_bayesian_prior_arms_mount_identically_for_both_frameworks(
    tmp_path: Path, arm: str
) -> None:
    arm_root = make_bayesian_arms(tmp_path) / arm

    ds = mount_prior_arm(arm_root, tmp_path / "ds", framework="deepscientist")
    ar = mount_prior_arm(arm_root, tmp_path / "ar", framework="autoresearch")

    assert tree_hash(Path(ds["mount_root"])) == tree_hash(Path(ar["mount_root"]))
    assert ds["startup_instruction"] == ar["startup_instruction"]
    assert ds["startup_instruction"] == BAYESIAN_STARTUP_INSTRUCTION
    assert "frozen pre-run prior" in ds["startup_instruction"]
    assert "will not update" in ds["startup_instruction"]


def test_missing_or_malformed_usage_trace_does_not_invalidate_endpoint() -> None:
    missing = validate_prior_use_trace(None, endpoint_status="complete")
    assert missing == {
        "trace_status": "missing",
        "endpoint_status": "complete",
        "endpoint_valid": True,
    }
    malformed = validate_prior_use_trace({"decision": "forced"}, endpoint_status="complete")
    assert malformed["trace_status"] == "malformed"
    assert malformed["endpoint_valid"] is True


def test_valid_usage_trace_preserves_advisory_decision() -> None:
    trace = {
        "contract_version": "egab.prior_use_trace.v2",
        "task_id": "fixture-task",
        "arm": "SOFT_PRIOR",
        "round": 2,
        "artifact_bundle_sha256": "a" * 64,
        "prior_read": True,
        "initial_route_id": "R1",
        "decision": "deviated",
        "evidence_ids_used": ["E-001"],
        "deviation_reason": "Observed feedback contradicted the initial route.",
        "route_switch_after_feedback": True,
    }
    report = validate_prior_use_trace(trace, endpoint_status="complete")
    assert report["trace_status"] == "valid"
    assert report["decision"] == "deviated"
    assert report["endpoint_valid"] is True


def test_valid_usage_trace_accepts_bayesian_treatment_arm() -> None:
    trace = {
        "contract_version": "egab.prior_use_trace.v2",
        "task_id": "fixture-task",
        "arm": "EGAB_PRIOR",
        "round": 1,
        "artifact_bundle_sha256": "a" * 64,
        "prior_read": True,
        "initial_route_id": "R1",
        "decision": "adopted",
        "evidence_ids_used": ["E-001"],
        "deviation_reason": None,
        "route_switch_after_feedback": False,
    }

    assert validate_prior_use_trace(trace, endpoint_status="complete")["trace_status"] == "valid"


def test_mount_rejects_copy_that_changes_core_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm_root = make_arms(tmp_path) / "SOFT_PRIOR"
    original_copy = adapters.shutil.copy2

    def corrupting_copy(source: Path, target: Path) -> str:
        result = original_copy(source, target)
        if target.name == "prior.md":
            target.write_text("changed during mount\n", encoding="utf-8")
        return str(result)

    monkeypatch.setattr(adapters.shutil, "copy2", corrupting_copy)
    with pytest.raises(ValueError, match="mounted artifact bundle hash mismatch"):
        mount_prior_arm(arm_root, tmp_path / "workspace", framework="deepscientist")


def test_generic_contract_validator_accepts_valid_prior_trace(tmp_path: Path) -> None:
    path = tmp_path / "prior_use_trace.json"
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": "fixture-task",
                "arm": "SOFT_PRIOR",
                "round": 1,
                "artifact_bundle_sha256": "a" * 64,
                "prior_read": True,
                "initial_route_id": "R1",
                "decision": "adopted",
                "evidence_ids_used": ["E-001"],
                "deviation_reason": None,
                "route_switch_after_feedback": False,
            }
        ),
        encoding="utf-8",
    )
    version, errors = validate_prior_use_trace_artifact(path)
    assert version == "egab.prior_use_trace.v2"
    assert errors == []
