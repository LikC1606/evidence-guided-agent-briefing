from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from scripts.build_public_feedback_envelope import (
    ACTION_VERSION,
    ADAPTER_CONFIG_VERSION,
    BENCHMARK_FEEDBACK_VERSION,
    build_envelope,
    classify_measurement,
    validate_action_record,
    validate_adapter_config,
    validate_benchmark_feedback,
)
from scripts.prior_protocol import sha256_file
from scripts.prior_study import PUBLIC_FEEDBACK_VERSION


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"
PRODUCER = ROOT / "scripts/build_public_feedback_envelope.py"


def make_action(*, targets: list[str] | None = None) -> dict[str, Any]:
    return {
        "contract_version": ACTION_VERSION,
        "task_id": "adapter-task",
        "run_id": "adapter-run",
        "round": 1,
        "event_type": "experiment",
        "phase": "diagnose",
        "action_id": "action-1",
        "action_summary": "Run a public matched contrast.",
        "selected_reason": "The contrast separates the declared public hypotheses.",
        "cost": 1,
        "expected_discrimination": 0.8,
        "target_card_ids": targets if targets is not None else ["C001"],
        "candidate": {
            "candidate_id": "candidate-1",
            "parent_ids": ["baseline"],
            "artifact_ref": None,
            "artifact_hash": None,
            "hypothesis": "The candidate improves the public score.",
            "rival": "The candidate is neutral or harmful.",
            "changed_dimensions": ["public-factor"],
            "retain": True,
        },
        "final_uncertainties": [],
    }


def make_feedback(*, value: float = 0.8, measurements: bool = True) -> dict[str, Any]:
    return {
        "contract_version": BENCHMARK_FEEDBACK_VERSION,
        "observation_id": "observation-1",
        "observation_quality": "valid",
        "public_score": 0.6,
        "public_payload": {"calibration_score": 0.6},
        "card_measurements": (
            [{"card_id": "C001", "value": value, "evidence_refs": ["public-contrast-1"]}]
            if measurements
            else []
        ),
    }


def make_config(source_hash: str) -> dict[str, Any]:
    return {
        "contract_version": ADAPTER_CONFIG_VERSION,
        "adapter_id": "threshold-public-adapter",
        "adapter_version": "v1",
        "public_feedback_source_hash": source_hash,
        "card_rules": [
            {
                "card_id": "C001",
                "support_min": 0.7,
                "contradiction_max": 0.3,
                "supported_reason": "The frozen public statistic reached its support threshold.",
                "contradicted_reason": "The frozen public statistic reached its contradiction threshold.",
                "ambiguous_reason": "The frozen public statistic remained between thresholds.",
                "next_test": "Run the predeclared robustness contrast.",
            }
        ],
    }


def test_threshold_adapter_builds_provenance_bound_envelope(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    config = make_config(sha256_file(source))

    envelope = build_envelope(
        make_action(),
        make_feedback(),
        config,
        executable_hash=sha256_file(PRODUCER),
        configuration_hash="sha256:" + "1" * 64,
        public_feedback_source_hash=sha256_file(source),
    )

    assert envelope["contract_version"] == PUBLIC_FEEDBACK_VERSION
    assert envelope["card_signals"][0]["outcome"] == "supported"
    assert envelope["candidate"]["public_score"] == 0.6
    assert envelope["public_payload"]["card_measurements"][0]["value"] == 0.8
    assert envelope["producer"]["executable_hash"] == sha256_file(PRODUCER)


@pytest.mark.parametrize(
    ("value", "quality", "expected"),
    [(0.8, "valid", "supported"), (0.2, "valid", "contradicted"), (0.5, "valid", "ambiguous"), (0.8, "invalid", "ambiguous")],
)
def test_threshold_classification(value: float, quality: str, expected: str) -> None:
    rule = make_config("sha256:" + "0" * 64)["card_rules"][0]
    measurement = {"card_id": "C001", "value": value, "evidence_refs": ["public"]}

    outcome, _ = classify_measurement(rule, measurement, quality=quality)

    assert outcome == expected


def test_control_action_emits_no_card_indexed_signal(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    config = make_config(sha256_file(source))

    envelope = build_envelope(
        make_action(targets=[]),
        make_feedback(measurements=False),
        config,
        executable_hash=sha256_file(PRODUCER),
        configuration_hash="sha256:" + "1" * 64,
        public_feedback_source_hash=sha256_file(source),
    )

    assert envelope["target_card_ids"] == []
    assert envelope["card_signals"] == []


def test_adapter_rejects_public_checker_hash_drift(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('changed public checker')\n", encoding="utf-8")
    config = make_config("sha256:" + "0" * 64)

    with pytest.raises(ValueError, match="does not match frozen adapter config"):
        build_envelope(
            make_action(),
            make_feedback(),
            config,
            executable_hash=sha256_file(PRODUCER),
            configuration_hash="sha256:" + "1" * 64,
            public_feedback_source_hash=sha256_file(source),
        )


def test_adapter_rejects_unmatched_card_measurements(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    config = make_config(sha256_file(source))
    feedback = make_feedback()
    feedback["card_measurements"][0]["card_id"] = "C002"

    with pytest.raises(ValueError, match="cover action targets exactly"):
        build_envelope(
            make_action(),
            feedback,
            config,
            executable_hash=sha256_file(PRODUCER),
            configuration_hash="sha256:" + "1" * 64,
            public_feedback_source_hash=sha256_file(source),
        )


def test_adapter_inputs_validate_against_schemas(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    fixtures = [
        ("public_action_record.schema.json", make_action()),
        ("benchmark_public_feedback.schema.json", make_feedback()),
        ("public_feedback_adapter_config.schema.json", make_config(sha256_file(source))),
    ]
    for schema_name, payload in fixtures:
        schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(payload)
    assert validate_action_record(fixtures[0][1])["status"] == "ok"
    assert validate_benchmark_feedback(fixtures[1][1])["status"] == "ok"
    assert validate_adapter_config(fixtures[2][1])["status"] == "ok"


def test_prior_feedback_cli_writes_frozen_producer_envelope(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    action_path = tmp_path / "action.json"
    feedback_path = tmp_path / "feedback.json"
    config_path = tmp_path / "adapter.json"
    output_path = tmp_path / "envelope.json"
    action_path.write_text(json.dumps(make_action(), indent=2) + "\n", encoding="utf-8")
    feedback_path.write_text(json.dumps(make_feedback(), indent=2) + "\n", encoding="utf-8")
    config_path.write_text(json.dumps(make_config(sha256_file(source)), indent=2) + "\n", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-feedback",
            "--action",
            str(action_path),
            "--public-feedback",
            str(feedback_path),
            "--config",
            str(config_path),
            "--public-feedback-source",
            str(source),
            "--output",
            str(output_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    payload = json.loads(completed.stdout)
    envelope = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["status"] == "ok"
    assert envelope["producer"]["configuration_hash"] == sha256_file(config_path)
    assert envelope["producer"]["executable_hash"] == sha256_file(PRODUCER)


def test_producer_to_control_scaffold_cli_chain(tmp_path: Path) -> None:
    source = tmp_path / "public_checker.py"
    source.write_text("print('public score')\n", encoding="utf-8")
    action = make_action(targets=[])
    feedback = make_feedback(measurements=False)
    action_path = tmp_path / "action.json"
    feedback_path = tmp_path / "feedback.json"
    config_path = tmp_path / "adapter.json"
    envelope_path = tmp_path / "envelope.json"
    public_dir = tmp_path / "agent"
    verifier_dir = tmp_path / "verifier"
    action_path.write_text(json.dumps(action, indent=2) + "\n", encoding="utf-8")
    feedback_path.write_text(json.dumps(feedback, indent=2) + "\n", encoding="utf-8")
    config = make_config(sha256_file(source))
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    init = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "init",
            "--task-id",
            "adapter-task",
            "--run-id",
            "adapter-run",
            "--arm",
            "NATIVE",
            "--budget",
            "4",
            "--budget-unit",
            "rounds",
            "--direction",
            "higher",
            "--adapter-id",
            config["adapter_id"],
            "--adapter-version",
            config["adapter_version"],
            "--adapter-executable",
            str(PRODUCER),
            "--adapter-config",
            str(config_path),
            "--public-output-dir",
            str(public_dir),
            "--verifier-output-dir",
            str(verifier_dir),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert init.returncode == 0, init.stdout + init.stderr
    produce = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-feedback",
            "--action",
            str(action_path),
            "--public-feedback",
            str(feedback_path),
            "--config",
            str(config_path),
            "--public-feedback-source",
            str(source),
            "--output",
            str(envelope_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert produce.returncode == 0, produce.stdout + produce.stderr
    update = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "update",
            "--state",
            str(public_dir / "public_run_state.json"),
            "--binding",
            str(verifier_dir / "public_feedback_binding.json"),
            "--envelope",
            str(envelope_path),
            "--adapter-executable",
            str(PRODUCER),
            "--adapter-config",
            str(config_path),
            "--overwrite",
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert update.returncode == 0, update.stdout + update.stderr
    state = json.loads((public_dir / "public_run_state.json").read_text(encoding="utf-8"))
    assert state["round"] == 1
    assert state["incumbent_candidate_id"] == "candidate-1"
    assert "arm" not in state
