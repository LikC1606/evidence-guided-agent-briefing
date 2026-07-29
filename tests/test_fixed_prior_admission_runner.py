from __future__ import annotations

import json
import subprocess

import pytest

from scripts.finalize_fixed_prior_v12 import finalize_v12
from scripts.run_fixed_prior_admission_codex import (
    ASSESSMENT_INPUT_FIELDS,
    admission_assessment_schema,
    render_admission_prompt,
    run_admission_audit,
)
from scripts.task_prior_contracts import atomic_write_json
from test_generate_fixed_prior_arms import _package, _v12_inputs


def test_admission_schema_and_prompt_forbid_candidate_generation(tmp_path) -> None:
    schema = admission_assessment_schema(3)
    prompt = render_admission_prompt(
        task_contract_path=tmp_path / "task.json",
        prior_path=tmp_path / "prior.json",
        decision_bridge_path=tmp_path / "bridge.json",
        native_hypothesis_path=tmp_path / "native.json",
        source_robustness_path=tmp_path / "robustness.json",
        response_path=tmp_path / "assessment.json",
    )

    assert schema["properties"]["assessments"]["minItems"] == 3
    assert "same_action" in repr(schema)
    assert "opposing" in repr(schema)
    assert "cannot repair the prior" in " ".join(prompt.split())
    assert "Do not propose methods" in prompt
    assert "create no other files" in prompt
    assert "Native-visible task contract" in prompt
    assert "controller-only fields" in prompt
    normalized = " ".join(prompt.split())
    assert "two materially different legal mechanism families" in normalized
    assert "changes their expected-utility ordering" in normalized
    assert "corrective prior information" in normalized
    assert "an unobservable task label is not separating" in normalized


def test_replay_auditor_and_finalizer_generate_bound_v12_arms(tmp_path) -> None:
    package = _package(tmp_path / "package")
    native, expected_audit = _v12_inputs(package)
    native["contract_version"] = "egab.scientific_hypothesis.v1"
    native["round"] = 1
    native_path = tmp_path / "native.json"
    atomic_write_json(native_path, native)
    replay_path = tmp_path / "replay.json"
    atomic_write_json(
        replay_path, {"assessments": [
            {
                key: row[key]
                for key in (
                    "factor_id",
                    "task_contract_overlap",
                    "native_hypothesis_overlap",
                    "decision_separation",
                    "rationale",
                )
            }
            for row in expected_audit["factors"]
        ]}
    )

    audit = run_admission_audit(
        package_root=package,
        native_hypothesis_path=native_path,
        output_root=tmp_path / "audit-run",
        codex_home=tmp_path / "unused-codex-home",
        assessment_replay=replay_path,
    )
    decision = finalize_v12(
        package_root=package,
        native_hypothesis_path=native_path,
        admission_audit_path=tmp_path / "audit-run" / "admission_audit.json",
        output_root=tmp_path / "final",
    )

    assert audit["status"] == "admitted"
    status = json.loads(
        (tmp_path / "audit-run" / "admission_status.json").read_text()
    )
    assert status["output_transport"] == "replay"
    assert decision["treatment_arms_generated"] is True
    assert len(decision["arms"]) == 5


def test_admission_runner_rejects_native_outcome_artifact(tmp_path) -> None:
    package = _package(tmp_path / "package")
    native, _ = _v12_inputs(package)
    native.update({"round": 1, "metric_value": 0.9})
    native_path = tmp_path / "native.json"
    atomic_write_json(native_path, native)
    replay_path = tmp_path / "replay.json"
    atomic_write_json(replay_path, {"assessments": []})

    with pytest.raises(ValueError, match="outcome information"):
        run_admission_audit(
            package_root=package,
            native_hypothesis_path=native_path,
            output_root=tmp_path / "audit-run",
            codex_home=tmp_path / "unused-codex-home",
            assessment_replay=replay_path,
        )


def test_real_admission_uses_workspace_file_transport(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _package(tmp_path / "package")
    native, expected_audit = _v12_inputs(package)
    native.update({"contract_version": "egab.scientific_hypothesis.v1", "round": 1})
    native_path = tmp_path / "native.json"
    atomic_write_json(native_path, native)
    output = tmp_path / "audit-run"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert "--output-schema" not in command
        assert "--output-last-message" not in command
        atomic_write_json(
            output / "admission_assessments.json",
            {
                "assessments": [
                    {
                        key: row[key]
                        for key in ASSESSMENT_INPUT_FIELDS
                    }
                    for row in expected_audit["factors"]
                ]
            },
        )
        return subprocess.CompletedProcess(command, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(
        "scripts.run_fixed_prior_admission_codex.subprocess.run", fake_run
    )
    audit = run_admission_audit(
        package_root=package,
        native_hypothesis_path=native_path,
        output_root=output,
        codex_home=tmp_path / "codex-home",
    )

    assert audit["status"] == "admitted"
    status = json.loads((output / "admission_status.json").read_text())
    assert status["output_transport"] == "workspace_files"
