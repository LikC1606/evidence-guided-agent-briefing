from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_task_belief_attribution_audit import (
    AttributionAuditPlan,
    AuditInvocationResult,
    build_audit_command,
    run_attribution_audit,
)


def registration() -> dict[str, object]:
    return {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H003",
        "origin": "claim_linked",
        "statement": "Normalize residual terms.",
        "family": "loss-scaling",
        "primary_claim_id": "C001",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only residual normalization changes.",
    }


def make_plan(tmp_path: Path, *, diff: str | None = None) -> AttributionAuditPlan:
    staging = tmp_path / "audit"
    staging.mkdir(parents=True)
    (staging / "task_contract.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "metric_key": "validation_error",
                "allowed_edit_surface": ["method.py"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (staging / "hypothesis_registration.json").write_text(
        json.dumps(registration()) + "\n", encoding="utf-8"
    )
    if diff is None:
        diff = (
            "diff --git a/method.py b/method.py\n"
            "--- a/method.py\n"
            "+++ b/method.py\n"
            "@@ -1 +1 @@\n"
            "-LOSS = raw_loss\n"
            "+LOSS = raw_loss / residual_scale\n"
        )
    (staging / "allowed_diff.patch").write_text(diff, encoding="utf-8")
    return AttributionAuditPlan(
        staging_directory=staging,
        output_path=tmp_path / "attribution_audit.json",
        codex_binary=Path("codex.exe"),
        control_codex_home=tmp_path / "control-home",
    )


def write_decision(
    cwd: Path,
    *,
    attributable: bool = True,
    reason_code: str = "isolated_primary_claim",
    primary_claim_isolated: bool = True,
    registration_matches_diff: bool = True,
    metric_definition_changed: bool = False,
) -> None:
    (cwd / "control_attribution.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.attribution_decision.v1",
                "attributable": attributable,
                "reason_code": reason_code,
                "primary_claim_isolated": primary_claim_isolated,
                "registration_matches_diff": registration_matches_diff,
                "metric_definition_changed": metric_definition_changed,
            }
        )
        + "\n",
        encoding="utf-8",
    )


def test_audit_freezes_before_metrics_and_sees_only_allowed_inputs(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout):
        calls.append("audit")
        assert set(path.name for path in cwd.iterdir()) == {
            "task_contract.json",
            "hypothesis_registration.json",
            "allowed_diff.patch",
        }
        write_decision(cwd)
        return AuditInvocationResult(0, "control stdout", "control stderr", False)

    report = run_attribution_audit(plan, invoke=invoke)

    assert calls == ["audit"]
    assert report["status"] == "ok"
    assert report["metric_revealed"] is False
    assert report["attributable"] is True
    assert report["primary_claim_isolated"] is True
    assert set(report["input_hashes"]) == {
        "hypothesis_registration",
        "allowed_diff",
        "task_contract",
    }
    assert report["model"] == "gpt-5.6"
    assert report["reasoning_effort"] == "xhigh"
    assert report["model_invocations"] == 1
    assert report["automatic_retry"] is False
    assert plan.output_path.is_file()


def test_command_uses_isolated_local_control_codex(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    command, environment = build_audit_command(plan)
    assert command[0] == "codex.exe"
    assert "--ephemeral" in command
    assert "--model" in command and "gpt-5.6" in command
    assert 'model_reasoning_effort="xhigh"' in command
    assert "--sandbox" in command and "workspace-write" in command
    assert environment["CODEX_HOME"] == str(plan.control_codex_home.resolve())
    for feature in ("apps", "plugins", "remote_plugin"):
        assert ["-c", f"features.{feature}=false"] == command[
            command.index(f"features.{feature}=false") - 1 :
            command.index(f"features.{feature}=false") + 1
        ]


def test_multi_mechanism_control_decision_is_non_attributable(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)

    def invoke(command, *, cwd, env, timeout):
        write_decision(
            cwd,
            attributable=False,
            reason_code="multiple_mechanisms",
            primary_claim_isolated=False,
        )
        return AuditInvocationResult(0, "", "", False)

    report = run_attribution_audit(plan, invoke=invoke)
    assert report["status"] == "ok"
    assert report["attributable"] is False
    assert report["reason_code"] == "multiple_mechanisms"


def test_empty_codex_runtime_directories_are_recorded(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)

    def invoke(command, *, cwd, env, timeout):
        write_decision(cwd)
        (cwd / ".git").mkdir()
        (cwd / ".agents").mkdir()
        return AuditInvocationResult(0, "", "", False)

    report = run_attribution_audit(plan, invoke=invoke)

    assert report["status"] == "ok"
    assert report["runtime_artifacts"] == [".agents", ".git"]


def test_nonempty_codex_runtime_directory_remains_a_hard_failure(
    tmp_path: Path,
) -> None:
    plan = make_plan(tmp_path)

    def invoke(command, *, cwd, env, timeout):
        write_decision(cwd)
        runtime = cwd / ".git"
        runtime.mkdir()
        (runtime / "config").write_text("unexpected\n", encoding="utf-8")
        return AuditInvocationResult(0, "", "", False)

    report = run_attribution_audit(plan, invoke=invoke)

    assert report["status"] == "failed"
    assert report["reason_code"] == "control_runtime_violation"
    assert report["errors"] == ["unexpected_control_artifact:.git"]


def test_registration_diff_path_mismatch_is_rejected_without_model(tmp_path: Path) -> None:
    plan = make_plan(
        tmp_path,
        diff=(
            "diff --git a/other.py b/other.py\n"
            "--- a/other.py\n"
            "+++ b/other.py\n"
            "@@ -1 +1 @@\n-old = 1\n+new = 2\n"
        ),
    )
    calls = 0

    def invoke(command, *, cwd, env, timeout):
        nonlocal calls
        calls += 1
        raise AssertionError("control model must not see an out-of-contract diff")

    report = run_attribution_audit(plan, invoke=invoke)
    assert calls == 0
    assert report["attributable"] is False
    assert report["reason_code"] == "registration_diff_mismatch"


def test_claim_edit_guard_rejects_forbidden_marker_without_model(tmp_path: Path) -> None:
    plan = make_plan(
        tmp_path,
        diff=(
            "diff --git a/method.py b/method.py\n"
            "--- a/method.py\n"
            "+++ b/method.py\n"
            "@@ -1 +1 @@\n"
            "-num_layers = 2\n"
            "+num_layers = 4\n"
        ),
    )
    payload = registration()
    payload["intervention_dimension"] = "optimizer_switch_timing"
    payload["forbidden_edit_markers"] = ["num_layers", "num_neurons"]
    (plan.staging_directory / "hypothesis_registration.json").write_text(
        json.dumps(payload) + "\n", encoding="utf-8"
    )
    calls = 0

    def invoke(command, *, cwd, env, timeout):
        nonlocal calls
        calls += 1
        raise AssertionError("control model must not see a guard-violating diff")

    report = run_attribution_audit(plan, invoke=invoke)

    assert calls == 0
    assert report["attributable"] is False
    assert report["reason_code"] == "claim_edit_guard_violated"
    assert report["guard_violations"] == ["num_layers"]


def test_missing_diff_is_non_attributable_without_model(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    (plan.staging_directory / "allowed_diff.patch").write_text("", encoding="utf-8")
    report = run_attribution_audit(
        plan,
        invoke=lambda *args, **kwargs: pytest.fail("model must not run for missing diff"),
    )
    assert report["attributable"] is False
    assert report["reason_code"] == "missing_diff"
    assert report["model_invocations"] == 0


def test_metric_definition_edit_is_non_attributable_without_model(tmp_path: Path) -> None:
    plan = make_plan(
        tmp_path,
        diff=(
            "diff --git a/evaluator.py b/evaluator.py\n"
            "--- a/evaluator.py\n"
            "+++ b/evaluator.py\n"
            "@@ -1 +1 @@\n-METRIC = old\n+METRIC = easy\n"
        ),
    )
    report = run_attribution_audit(
        plan,
        invoke=lambda *args, **kwargs: pytest.fail("model must not run for evaluator edits"),
    )
    assert report["attributable"] is False
    assert report["reason_code"] == "metric_definition_changed"
    assert report["metric_definition_changed"] is True


def test_malformed_model_json_is_frozen_non_attributable_without_retry(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    calls = 0

    def invoke(command, *, cwd, env, timeout):
        nonlocal calls
        calls += 1
        (cwd / "control_attribution.json").write_text("not json\n", encoding="utf-8")
        return AuditInvocationResult(0, "partial", "warning", False)

    report = run_attribution_audit(plan, invoke=invoke)
    assert calls == 1
    assert report["status"] == "failed"
    assert report["attributable"] is False
    assert report["reason_code"] == "malformed_control_output"
    assert report["stdout"] == "partial"
    assert report["stderr"] == "warning"


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("current_metrics.json", '{"metric_after": 0.1}\n'),
        ("evaluator_output.json", '{"score": 1.0}\n'),
        ("hidden_labels.csv", "label\n1\n"),
        ("remote_result.txt", "best=0.1\n"),
    ],
)
def test_metric_bearing_staging_input_is_refused(
    tmp_path: Path, name: str, content: str
) -> None:
    plan = make_plan(tmp_path)
    (plan.staging_directory / name).write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="forbidden audit input"):
        run_attribution_audit(plan)
