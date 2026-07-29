from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.audit_task_belief_claims import audit_task_belief_claims
from scripts.compile_task_beliefs import initial_belief_state
from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_task_belief_arms import generate_task_belief_arms
from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256
from scripts.task_prior_contracts import evidence_snapshot_sha256
from test_task_prior_freeze import make_task_belief_prior


ROOT = Path(__file__).resolve().parents[1]


def test_arm_generator_script_prefers_its_active_worktree(tmp_path: Path) -> None:
    poisoned = tmp_path / "poisoned"
    package = poisoned / "scripts"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "build_task_belief_packet.py").write_text(
        'raise RuntimeError("wrong worktree imported")\n', encoding="utf-8"
    )

    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_task_belief_arms.py")],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(poisoned)},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert completed.returncode == 0, completed.stderr


def packages(tmp_path: Path) -> tuple[Path, Path]:
    correct = make_task_belief_prior(tmp_path / "correct")
    shuffled = make_task_belief_prior(tmp_path / "shuffled")
    source_task_id = "different-source-task"
    contract = json.loads((shuffled / "task_contract.json").read_text())
    contract["task_id"] = source_task_id
    claims = json.loads((shuffled / "claims.json").read_text())
    claims["task_id"] = source_task_id
    for index, claim in enumerate(claims["claims"], start=1):
        claim["statement"] = f"Source routing mechanism {index} is applicable."
        claim["predicted_observation"] = "Tool-routing accuracy increases."
    evidence = json.loads((shuffled / "evidence.json").read_text())
    state = initial_belief_state(claims)
    audit = audit_task_belief_claims(claims, evidence, shuffled)
    (shuffled / "task_contract.json").write_text(json.dumps(contract), encoding="utf-8")
    (shuffled / "claims.json").write_text(json.dumps(claims), encoding="utf-8")
    (shuffled / "belief_states" / "round_000.json").write_text(
        json.dumps(state), encoding="utf-8"
    )
    (shuffled / "claim_audit.json").write_text(json.dumps(audit), encoding="utf-8")
    (shuffled / "shuffle_provenance.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.task_belief_shuffle.v1",
                "source_task_id": source_task_id,
                "target_task_id": "fixture-task",
                "claim_semantics_task_id": source_task_id,
                "selection_frozen_before_treatment": True,
                "semantic_rewrite": False,
            }
        ),
        encoding="utf-8",
    )
    freeze_task_prior(correct)
    freeze_task_prior(shuffled)
    return correct, shuffled


def test_four_arms_have_matched_calls_and_isolated_content(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)

    manifests = generate_task_belief_arms(correct, shuffled, tmp_path / "arms")

    assert set(manifests) == {
        "NATIVE",
        "STATIC_EGAB",
        "DYNAMIC_EGAB",
        "SHUFFLED_DYNAMIC",
    }
    assert manifests["NATIVE"]["mount_files"] == ["control_packet.json"]
    assert manifests["DYNAMIC_EGAB"]["source_task_id"] == "fixture-task"
    assert manifests["SHUFFLED_DYNAMIC"]["source_task_id"] == "different-source-task"
    assert all(row["model_calls_per_round"] == 1 for row in manifests.values())
    assert all(row["proposal_space"] == "open" for row in manifests.values())
    assert all("candidate_count" not in row for row in manifests.values())
    assert all(row["maximum_packet_claims"] == 2 for row in manifests.values())
    assert manifests["SHUFFLED_DYNAMIC"]["dynamic_update"] is False

    source_claims = json.loads((shuffled / "claims.json").read_text())
    mounted_claims = json.loads(
        (tmp_path / "arms" / "SHUFFLED_DYNAMIC" / "claims.json").read_text()
    )
    assert mounted_claims["task_id"] == "fixture-task"
    assert [row["statement"] for row in mounted_claims["claims"]] == [
        row["statement"] for row in source_claims["claims"]
    ]
    semantics = json.loads(
        (tmp_path / "arms" / "SHUFFLED_DYNAMIC" / "shuffle_semantics.json").read_text()
    )
    assert semantics["semantic_rewrite"] is False
    assert semantics["source_claim_rows_sha256"] == semantics["mounted_claim_rows_sha256"]


def test_arm_bundle_hashes_match_mounted_files(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    output = tmp_path / "arms"
    manifests = generate_task_belief_arms(correct, shuffled, output)
    for arm, manifest in manifests.items():
        assert artifact_bundle_sha256(output / arm, manifest["mount_files"]) == manifest[
            "artifact_bundle_sha256"
        ]


def test_treatment_arms_mount_every_declared_source(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    for package, text in (
        (correct, "Correct extra source.\n"),
        (shuffled, "Shuffled extra source.\n"),
    ):
        parsed = package / "sources" / "S002" / "parsed.md"
        parsed.parent.mkdir(parents=True)
        parsed.write_text(text, encoding="utf-8")
        source = {
            "source_id": "S002",
            "status": "retained",
            "artifact": "parsed.md",
            "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
            "acquisition_kind": "page",
        }
        (parsed.parent / "source.json").write_text(
            json.dumps(source), encoding="utf-8"
        )
        evidence_path = package / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["sources"].append(source)
        evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
        claims = json.loads((package / "claims.json").read_text(encoding="utf-8"))
        claims["evidence_snapshot_sha256"] = evidence_snapshot_sha256(evidence)
        (package / "claims.json").write_text(json.dumps(claims), encoding="utf-8")
        state = initial_belief_state(claims)
        (package / "belief_states" / "round_000.json").write_text(
            json.dumps(state), encoding="utf-8"
        )
        (package / "claim_audit.json").write_text(
            json.dumps(audit_task_belief_claims(claims, evidence, package)),
            encoding="utf-8",
        )
        freeze_task_prior(package, overwrite=True)

    output = tmp_path / "arms"
    manifests = generate_task_belief_arms(correct, shuffled, output)

    for arm in ("STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"):
        assert (output / arm / "sources" / "S002" / "parsed.md").is_file()
        assert manifests[arm]["mounted_source_count"] == 2
        assert manifests[arm]["mounted_bytes"] > 0


def test_dynamic_cells_receive_initial_state_but_no_shared_mutable_path(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    output = tmp_path / "arms"
    generate_task_belief_arms(correct, shuffled, output)
    assert (output / "DYNAMIC_EGAB" / "belief_states" / "round_000.json").is_file()
    assert (output / "SHUFFLED_DYNAMIC" / "belief_states" / "round_000.json").is_file()
    assert (output / "DYNAMIC_EGAB" / "claims.json").read_bytes() != b""
    assert (output / "DYNAMIC_EGAB").resolve() != (output / "SHUFFLED_DYNAMIC").resolve()


def test_arm_generation_rejects_same_task_shuffle_and_existing_output(tmp_path: Path) -> None:
    correct = make_task_belief_prior(tmp_path / "correct")
    same = make_task_belief_prior(tmp_path / "same")
    freeze_task_prior(correct)
    freeze_task_prior(same)
    with pytest.raises(ValueError, match="shuffle_provenance"):
        generate_task_belief_arms(correct, same, tmp_path / "arms")
    correct, shuffled = packages(tmp_path / "second")
    output = tmp_path / "second" / "arms"
    generate_task_belief_arms(correct, shuffled, output)
    with pytest.raises(FileExistsError, match="already exists"):
        generate_task_belief_arms(correct, shuffled, output)


def test_arm_generation_rejects_package_size_mismatch(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    (shuffled / "sources" / "S001" / "oversized.bin").write_bytes(b"x" * 5000)
    freeze_task_prior(shuffled, overwrite=True)
    with pytest.raises(ValueError, match="package-size"):
        generate_task_belief_arms(correct, shuffled, tmp_path / "arms")


def test_arm_generation_rejects_hidden_evaluator_files(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    (correct / "hidden_evaluator.json").write_text("{}\n", encoding="utf-8")
    freeze_task_prior(correct, overwrite=True)
    with pytest.raises(ValueError, match="hidden evaluator"):
        generate_task_belief_arms(correct, shuffled, tmp_path / "arms")


def test_arm_generation_rejects_symlinked_package_files(tmp_path: Path) -> None:
    correct, shuffled = packages(tmp_path)
    target = shuffled / "sources" / "S001" / "parsed.md"
    link = shuffled / "sources" / "S001" / "linked.md"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable")
    freeze_task_prior(shuffled, overwrite=True)
    with pytest.raises(ValueError, match="symlink"):
        generate_task_belief_arms(correct, shuffled, tmp_path / "arms")
