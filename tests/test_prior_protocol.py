from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from scripts.prior_protocol import (
    BUNDLE_VERSION,
    CARD_VERSION,
    ANNOTATION_VERSION,
    apply_ledger_event,
    build_free_text_manifest,
    build_manifest,
    build_native_manifest,
    finalize_ledger,
    initial_ledger,
    ledger_metrics,
    render_free_text_prior,
    render_prior,
    sha256_file,
    sha256_payload,
    source_fingerprint,
    validate_bundle,
    validate_free_text_manifest,
    validate_ledger,
    validate_ledger_annotation,
    validate_manifest,
    validate_native_manifest,
    validate_source_snapshots,
)


ROOT = Path(__file__).resolve().parents[1]


def make_source(root: Path, source_id: str, passage: str) -> dict[str, Any]:
    snapshot_dir = root / "source_snapshots"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    path = snapshot_dir / f"{source_id}.txt"
    path.write_text(f"Frozen source snapshot\n\n{passage}\n", encoding="utf-8")
    return {
        "source_id": source_id,
        "title": f"Source {source_id}",
        "locator": f"https://example.test/{source_id}",
        "snapshot_path": f"source_snapshots/{source_id}.txt",
        "snapshot_hash": sha256_file(path),
        "snapshot_kind": "content",
        "spans": [passage],
    }


def make_card(
    card_id: str,
    source: dict[str, Any],
    weight: float,
) -> dict[str, Any]:
    return {
        "contract_version": CARD_VERSION,
        "card_id": card_id,
        "source_ids": [source["source_id"]],
        "role": f"Role for {card_id}",
        "claim": f"A matched change for {card_id} produces a directional response.",
        "rival": f"The matched response for {card_id} is null or driven by another factor.",
        "test": {
            "design": f"Compare reference and changed levels for {card_id}",
            "cost": 2,
            "expected_observation": "A stable directional matched contrast",
        },
        "applicability": [f"The task exposes the role represented by {card_id}"],
        "falsification": ["A repeated valid matched null"],
        "abstain_if": ["The role is absent or the contrast is illegal"],
        "provenance": {
            "source_spans": list(source["spans"]),
            "source_fingerprint": source_fingerprint([source]),
            "review_status": "proxy_reviewed",
            "reviewer_type": "proxy_llm",
        },
        "priority": {"decision_relevance": weight, "criticality": "important"},
        "transfer": {
            "source_reliability": "high",
            "task_fit": "moderate",
            "transfer_uncertainty": "moderate",
        },
        "state": "unresolved",
        "evidence_count": 0,
        "contradiction_count": 0,
    }


def make_bundle(root: Path) -> dict[str, Any]:
    passages = [
        "Matched contrasts isolate a factor when other conditions remain fixed.",
        "A held-out measurement can challenge an apparent local trend.",
        "Repeated valid contradictions should lower confidence in a transferred prior.",
    ]
    sources = [make_source(root, f"S00{index}", passage) for index, passage in enumerate(passages, 1)]
    return {
        "contract_version": BUNDLE_VERSION,
        "task_id": "synthetic-task",
        "prior_version": "v1",
        "objective": "Resolve the most important factor distinctions under eight measurements.",
        "runtime": {
            "required_reads": ["program.md", "run_contract.json", "feedback_history.json"],
            "budget": 8,
            "budget_unit": "measurements",
            "finalization_rule": "Use the last decision only to submit the final answer.",
        },
        "sources": sources,
        "cards": [
            make_card("E001", sources[0], 0.9),
            make_card("E002", sources[1], 0.8),
            make_card("E003", sources[2], 0.7),
        ],
        "review": {"status": "proxy_reviewed", "reviewer_type": "proxy_llm"},
        "abstention": {"active": False, "reason": ""},
    }


def make_event(
    round_index: int,
    card_id: str,
    before: str,
    after: str,
    *,
    tags: list[str] | None = None,
    quality: str = "valid",
    redundant: bool = False,
    challenge: bool = False,
    held_out: bool = False,
    pivoted: list[str] | None = None,
) -> dict[str, Any]:
    update: dict[str, Any] = {
        "card_id": card_id,
        "state_before": before,
        "state_after": after,
        "evidence_refs": [f"obs-{round_index}"],
    }
    if before != after and after in {"contradicted", "retired"}:
        update["override_reason"] = "Valid feedback favors the registered rival."
    return {
        "round": round_index,
        "action_id": f"action-{round_index}",
        "action_summary": f"Measure a contrast for {card_id}",
        "cost": 2,
        "observation_quality": quality,
        "selected_reason": "Highest affordable unresolved distinction.",
        "expected_discrimination": 0.8,
        "actual_discrimination": 0.7 if quality == "valid" else None,
        "target_card_ids": [card_id],
        "design_tags": tags or ["matched_contrast"],
        "redundant": redundant,
        "challenge": challenge,
        "held_out": held_out,
        "finalization": False,
        "pivoted_from_cards": pivoted or [],
        "card_updates": [update],
    }


def final_event(round_index: int) -> dict[str, Any]:
    return {
        "round": round_index,
        "action_id": f"action-{round_index}",
        "action_summary": "Submit the final answer",
        "cost": 0,
        "observation_quality": "missing",
        "selected_reason": "The execution contract requires finalization.",
        "expected_discrimination": 0,
        "actual_discrimination": None,
        "target_card_ids": [],
        "design_tags": [],
        "redundant": False,
        "challenge": False,
        "held_out": False,
        "finalization": True,
        "pivoted_from_cards": [],
        "card_updates": [],
    }


def freeze_bundle(root: Path, bundle: dict[str, Any]) -> tuple[Path, Path, str, dict[str, Any]]:
    bundle_path = root / "prior_cards.json"
    task_contract = root / "task_context.json"
    bundle_path.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    task_contract.write_text('{"task_id": "synthetic-task"}\n', encoding="utf-8")
    rendered = render_prior(bundle)
    manifest = build_manifest(bundle, task_contract, rendered)
    return bundle_path, task_contract, rendered, manifest


def test_valid_bundle_and_frozen_source_snapshots(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)

    validation = validate_bundle(bundle)
    snapshots = validate_source_snapshots(bundle, tmp_path)

    assert validation["status"] == "ok"
    assert validation["stats"]["card_count"] == 3
    assert snapshots["status"] == "ok"
    assert snapshots["stats"]["checked_snapshot_count"] == 3


def test_bundle_rejects_unfrozen_span_fingerprint_and_leakage(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    bundle["cards"][0]["provenance"]["source_spans"] = ["A passage that was never frozen."]
    bundle["cards"][1]["provenance"]["source_fingerprint"] = "sha256:" + "0" * 64
    bundle["cards"][2]["claim"] = "The true answer is a hidden equation."

    validation = validate_bundle(bundle)

    assert validation["status"] == "failed"
    joined = "\n".join(validation["errors"])
    assert "absent from frozen sources" in joined
    assert "source_fingerprint does not match" in joined
    assert "answer-space or leakage phrase" in joined


def test_snapshot_validator_detects_changed_source_file(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    (tmp_path / bundle["sources"][0]["snapshot_path"]).write_text("changed\n", encoding="utf-8")

    validation = validate_source_snapshots(bundle, tmp_path)

    assert validation["status"] == "failed"
    assert any("snapshot_hash does not match" in error for error in validation["errors"])
    assert any("is absent" in error for error in validation["errors"])


def test_render_and_manifest_are_deterministic_and_tamper_evident(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, task_contract, rendered, manifest = freeze_bundle(tmp_path, bundle)

    assert render_prior(bundle) == rendered
    assert build_manifest(bundle, task_contract, rendered) == manifest
    assert validate_manifest(manifest, bundle, rendered, task_contract)["status"] == "ok"

    tampered = deepcopy(manifest)
    tampered["rendered_prior_hash"] = "sha256:" + "0" * 64
    validation = validate_manifest(tampered, bundle, rendered, task_contract)
    assert validation["status"] == "failed"
    assert any("rendered_prior_hash" in error for error in validation["errors"])

    rerendered_tamper = rendered + "Additional unregistered guidance.\n"
    rerendered_manifest = build_manifest(bundle, task_contract, rerendered_tamper)
    validation = validate_manifest(rerendered_manifest, bundle, rerendered_tamper, task_contract)
    assert validation["status"] == "failed"
    assert any("deterministic rendering" in error for error in validation["errors"])


def test_free_text_control_is_deterministic_balanced_and_verifier_isolated(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, task_contract, structured, _ = freeze_bundle(tmp_path, bundle)

    rendered = render_free_text_prior(bundle)
    manifest = build_free_text_manifest(bundle, task_contract, rendered, structured)
    validation = validate_free_text_manifest(
        manifest,
        bundle,
        rendered,
        task_contract,
        structured,
        max_relative_word_delta=0.25,
    )

    assert render_free_text_prior(bundle) == rendered
    assert validation["status"] == "ok"
    assert manifest["source_fingerprint"] == validate_bundle(bundle)["stats"]["source_fingerprint"]
    assert manifest["relative_word_delta"] <= 0.25
    assert "## Prior Cards" not in rendered
    assert "- Claim:" not in rendered
    assert '"card_id"' not in rendered
    for forbidden in ["prior_cards.json", "prior_manifest.json", "source_snapshots/", "policy_ir.json"]:
        assert forbidden not in rendered

    tampered_text = rendered + "Additional unregistered prose.\n"
    tampered_manifest = build_free_text_manifest(bundle, task_contract, tampered_text, structured)
    tampered_validation = validate_free_text_manifest(
        tampered_manifest,
        bundle,
        tampered_text,
        task_contract,
        structured,
        max_relative_word_delta=0.25,
    )
    assert tampered_validation["status"] == "failed"
    assert any("deterministic prose rendering" in error for error in tampered_validation["errors"])


def test_native_manifest_freezes_a_no_visible_prior_profile(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, task_contract, _, _ = freeze_bundle(tmp_path, bundle)
    manifest = build_native_manifest(bundle, task_contract)

    assert validate_native_manifest(manifest, bundle, task_contract)["status"] == "ok"
    assert manifest["visibility"]["agent_visible_artifacts"] == []
    assert "AGENTS.md" in manifest["visibility"]["forbidden_artifacts"]

    tampered = deepcopy(manifest)
    tampered["visibility"]["agent_visible_artifacts"] = ["AGENTS.md"]
    assert validate_native_manifest(tampered, bundle, task_contract)["status"] == "failed"


def test_ledger_replays_transitions_and_rejects_tampering(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, _, _, manifest = freeze_bundle(tmp_path, bundle)
    ledger = initial_ledger(bundle, sha256_payload(manifest), arm="STRUCTURED_PRIOR", seed="1")
    ledger = apply_ledger_event(ledger, make_event(1, "E001", "unresolved", "supported"))
    ledger = finalize_ledger(ledger, final_event(2), ["E002 and E003 remain unresolved."])

    assert validate_ledger(ledger, bundle, manifest)["status"] == "ok"

    tampered = deepcopy(ledger)
    tampered["cards"][0]["evidence_count"] = 99
    validation = validate_ledger(tampered, bundle, manifest)
    assert validation["status"] == "failed"
    assert any("does not match replayed rounds" in error for error in validation["errors"])


def test_nonvalid_observation_cannot_change_card_state(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, _, _, manifest = freeze_bundle(tmp_path, bundle)
    ledger = initial_ledger(bundle, sha256_payload(manifest))
    event = make_event(1, "E001", "unresolved", "supported", quality="ambiguous")

    with pytest.raises(ValueError, match="ambiguous observation cannot change"):
        apply_ledger_event(ledger, event)


def test_annotation_provenance_rejects_self_report_for_primary_driy(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, _, _, manifest = freeze_bundle(tmp_path, bundle)
    annotation = {
        "contract_version": ANNOTATION_VERSION,
        "mode": "deterministic_harness",
        "annotator_id": "fixture-harness-v1",
        "rubric_hash": sha256_payload({"rubric": "fixed"}),
        "source_trace_hash": sha256_payload({"trace": "raw"}),
        "arm_blinded": True,
        "arm_invariant": True,
        "double_annotation_rate": 0,
        "agreement_metric": None,
        "agreement_value": None,
    }
    ledger = initial_ledger(
        bundle,
        sha256_payload(manifest),
        arm="STRUCTURED_PRIOR",
        seed="1",
        annotation=annotation,
    )

    assert validate_ledger_annotation(annotation, require_primary=True)["status"] == "ok"
    assert validate_ledger(ledger, bundle, manifest)["status"] == "ok"

    self_report = deepcopy(annotation)
    self_report["mode"] = "agent_self_report"
    validation = validate_ledger_annotation(self_report, require_primary=True)
    assert validation["status"] == "failed"
    assert any("cannot be the sole primary" in error for error in validation["errors"])


def test_driy_requires_discriminating_design_and_respects_horizon(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    _, _, _, manifest = freeze_bundle(tmp_path, bundle)
    ledger = initial_ledger(bundle, sha256_payload(manifest), arm="STRUCTURED_PRIOR", seed="2")
    ledger = apply_ledger_event(ledger, make_event(1, "E001", "unresolved", "supported"))
    ledger = apply_ledger_event(
        ledger,
        make_event(
            2,
            "E002",
            "unresolved",
            "supported",
            tags=["unmatched_probe"],
            redundant=True,
            challenge=True,
        ),
    )
    ledger = apply_ledger_event(
        ledger,
        make_event(3, "E003", "unresolved", "contradicted", held_out=True),
    )
    ledger = apply_ledger_event(
        ledger,
        make_event(4, "E003", "contradicted", "contradicted", redundant=True),
    )
    ledger = finalize_ledger(ledger, final_event(5), [])

    primary = ledger_metrics(ledger, bundle, max_cost=4)
    full = ledger_metrics(ledger, bundle)

    assert primary["resolved_card_count"] == 1
    assert primary["driy"] == pytest.approx(0.225)
    assert primary["coverage_rate"] == pytest.approx(2 / 3, abs=1e-6)
    assert primary["matched_contrast_rate"] == pytest.approx(0.5)
    assert primary["redundant_measurement_rate"] == pytest.approx(0.5)
    assert primary["challenge_count"] == 1
    assert primary["finalization_compliant"] is None
    assert full["resolved_card_count"] == 2
    assert full["driy"] == pytest.approx(0.2)
    assert full["post_contradiction_repeat_count"] == 1
    assert full["held_out_count"] == 1
    assert full["finalization_compliant"] is True


def test_cli_render_validate_and_initialize_ledger(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    bundle_path, task_contract, _, _ = freeze_bundle(tmp_path, bundle)

    render = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-render",
            str(bundle_path),
            "--task-contract",
            str(task_contract),
            "--overwrite",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert render.returncode == 0, render.stderr or render.stdout
    assert json.loads(render.stdout)["status"] == "ok"
    assert (tmp_path / "native_manifest.json").is_file()

    validate = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-validate",
            str(bundle_path),
            "--task-contract",
            str(task_contract),
            "--agents",
            str(tmp_path / "AGENTS.md"),
            "--manifest",
            str(tmp_path / "prior_manifest.json"),
            "--require-reviewed",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert validate.returncode == 0, validate.stderr or validate.stdout

    ledger_path = tmp_path / "belief_ledger.json"
    initialize = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-ledger",
            "init",
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(tmp_path / "prior_manifest.json"),
            "--task-contract",
            str(task_contract),
            "--agents",
            str(tmp_path / "AGENTS.md"),
            "--output",
            str(ledger_path),
            "--arm",
            "STRUCTURED_PRIOR",
            "--seed",
            "1",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert initialize.returncode == 0, initialize.stderr or initialize.stdout
    assert json.loads(ledger_path.read_text(encoding="utf-8"))["rounds"] == []

    annotation_path = tmp_path / "annotation.json"
    annotation_path.write_text(
        json.dumps(
            {
                "contract_version": ANNOTATION_VERSION,
                "mode": "deterministic_harness",
                "annotator_id": "fixture-harness-v1",
                "rubric_hash": sha256_payload({"rubric": "fixed"}),
                "source_trace_hash": sha256_payload({"trace": "raw"}),
                "arm_blinded": True,
                "arm_invariant": True,
                "double_annotation_rate": 0,
                "agreement_metric": None,
                "agreement_value": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    annotate = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-ledger",
            "annotate",
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(tmp_path / "prior_manifest.json"),
            "--ledger",
            str(ledger_path),
            "--annotation-manifest",
            str(annotation_path),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert annotate.returncode == 0, annotate.stderr or annotate.stdout
    assert json.loads(ledger_path.read_text(encoding="utf-8"))["annotation"]["mode"] == "deterministic_harness"

    prose_dir = tmp_path / "prose"
    prose = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-free-text",
            str(bundle_path),
            "--task-contract",
            str(task_contract),
            "--match-agents",
            str(tmp_path / "AGENTS.md"),
            "--output-dir",
            str(prose_dir),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert prose.returncode == 0, prose.stderr or prose.stdout
    prose_payload = json.loads(prose.stdout)
    assert prose_payload["status"] == "ok"
    assert prose_payload["relative_word_delta"] <= 0.25
    assert (prose_dir / "free_text_prior.md").is_file()
    assert (prose_dir / "free_text_manifest.json").is_file()

    validate_all_arms = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-validate",
            str(bundle_path),
            "--task-contract",
            str(task_contract),
            "--agents",
            str(tmp_path / "AGENTS.md"),
            "--manifest",
            str(tmp_path / "prior_manifest.json"),
            "--free-text-prior",
            str(prose_dir / "free_text_prior.md"),
            "--free-text-manifest",
            str(prose_dir / "free_text_manifest.json"),
            "--native-manifest",
            str(tmp_path / "native_manifest.json"),
            "--require-reviewed",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert validate_all_arms.returncode == 0, validate_all_arms.stderr or validate_all_arms.stdout
    all_arm_checks = json.loads(validate_all_arms.stdout)["checks"]
    assert all_arm_checks["manifest"]["status"] == "ok"
    assert all_arm_checks["free_text_manifest"]["status"] == "ok"
    assert all_arm_checks["native_manifest"]["status"] == "ok"

    native_ledger = tmp_path / "native_ledger.json"
    initialize_native = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-ledger",
            "init",
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(tmp_path / "native_manifest.json"),
            "--task-contract",
            str(task_contract),
            "--output",
            str(native_ledger),
            "--arm",
            "NATIVE",
            "--seed",
            "1",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert initialize_native.returncode == 0, initialize_native.stderr or initialize_native.stdout

    prose_ledger = tmp_path / "prose_ledger.json"
    initialize_prose = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-ledger",
            "init",
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(prose_dir / "free_text_manifest.json"),
            "--task-contract",
            str(task_contract),
            "--visible-prior",
            str(prose_dir / "free_text_prior.md"),
            "--structured-reference",
            str(tmp_path / "AGENTS.md"),
            "--output",
            str(prose_ledger),
            "--arm",
            "FREE_TEXT",
            "--seed",
            "1",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert initialize_prose.returncode == 0, initialize_prose.stderr or initialize_prose.stdout


def test_checked_in_chemistry_example_is_frozen_and_reproducible() -> None:
    example = ROOT / "examples" / "activescibench-chem"
    bundle = json.loads((example / "prior_cards.json").read_text(encoding="utf-8"))
    rendered = (example / "AGENTS.md").read_text(encoding="utf-8")
    manifest = json.loads((example / "prior_manifest.json").read_text(encoding="utf-8"))

    assert validate_bundle(bundle)["status"] == "ok"
    assert validate_source_snapshots(bundle, example)["status"] == "ok"
    assert render_prior(bundle) == rendered
    assert build_manifest(bundle, example / "task_context.json", rendered) == manifest
    assert validate_manifest(manifest, bundle, rendered, example / "task_context.json")["status"] == "ok"

    native_manifest = json.loads((example / "native_manifest.json").read_text(encoding="utf-8"))
    assert build_native_manifest(bundle, example / "task_context.json") == native_manifest
    assert validate_native_manifest(native_manifest, bundle, example / "task_context.json")["status"] == "ok"

    prose = (example / "free_text_prior.md").read_text(encoding="utf-8")
    prose_manifest = json.loads((example / "free_text_manifest.json").read_text(encoding="utf-8"))
    assert render_free_text_prior(bundle) == prose
    assert build_free_text_manifest(bundle, example / "task_context.json", prose, rendered) == prose_manifest
    assert validate_free_text_manifest(
        prose_manifest,
        bundle,
        prose,
        example / "task_context.json",
        rendered,
        max_relative_word_delta=0.25,
    )["status"] == "ok"
