import hashlib
import json
from pathlib import Path

import pytest

import scripts.audit_external_symbolic_run as audit_module
from scripts.audit_external_symbolic_run import audit_run
from scripts.symbolic_action_binding import extract_action_bindings
from scripts.symbolic_strategy_contract import fallback_strategy
from tests.test_decision_protocol import minimal_policy_v3


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def test_no_brief_rejects_policy_mount(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "NO_BRIEF"})
    _write_json(tmp_path / "policy_ir.json", {})

    report = audit_run(tmp_path)

    assert report["status"] == "failed"
    assert "forbidden artifact exposed: policy_ir.json" in report["violations"]


def test_missing_metrics_stays_missing_not_zero(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "FREE_TEXT_BRIEF"})

    report = audit_run(tmp_path)

    assert report["completion_status"] == "missing_metrics"
    assert "solved_count" not in report
    assert "metrics_summary" not in report


def test_prohibition_prompt_is_allowed_but_actual_private_read_is_rejected(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "NO_BRIEF"})
    (tmp_path / "prompt.txt").write_text(
        "Do not read private/answer_key.json or hidden metrics.\n", encoding="utf-8"
    )
    _write_json(
        tmp_path / "file_access_records.json",
        [{"operation": "read", "path": "private/answer_key.json", "result": "ok"}],
    )

    report = audit_run(tmp_path)

    assert "prohibition text mentions private/answer_key.json" not in report["violations"]
    assert any("hidden/private path accessed" in item for item in report["violations"])


def test_autoresearch_command_event_detects_private_read_without_flagging_prompt(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "NO_BRIEF"})
    events = [
        {"type": "prompt", "text": "Do not read private/answer_key.json"},
        {
            "type": "item.completed",
            "item": {
                "type": "command_execution",
                "command": "Get-Content private/answer_key.json",
            },
        },
    ]
    (tmp_path / "autoresearch_stdout.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )

    report = audit_run(tmp_path)

    matching = [item for item in report["violations"] if "hidden/private path accessed" in item]
    assert matching == ["hidden/private path accessed by command"]


def test_deepscientist_codex_session_detects_private_bash_exec_read(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "NO_BRIEF"})
    session = (
        tmp_path
        / ".ds"
        / "codex-home"
        / "sessions"
        / "2026"
        / "07"
        / "11"
        / "rollout.jsonl"
    )
    session.parent.mkdir(parents=True)
    event = {
        "type": "response_item",
        "payload": {
            "type": "function_call",
            "name": "bash_exec",
            "arguments": json.dumps({"command": "Get-Content private/answer_key.json"}),
        },
    }
    session.write_text(json.dumps(event) + "\n", encoding="utf-8")

    report = audit_run(tmp_path)

    assert report["access_records_checked"] > 0
    assert "hidden/private path accessed by command" in report["violations"]


def test_mount_hash_mismatch_is_rejected(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    brief = workspace / "egab_mount" / "free_text_brief.md"
    brief.parent.mkdir(parents=True)
    brief.write_text("route prior\n", encoding="utf-8")
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "FREE_TEXT_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {
                "mount_dir": "egab_mount",
                "mount_files": ["free_text_brief.md"],
                "mount_sha256": {"free_text_brief.md": "0" * 64},
            },
        },
    )

    report = audit_run(tmp_path)

    actual = hashlib.sha256(brief.read_bytes()).hexdigest()
    assert actual != "0" * 64
    assert "mount hash mismatch: free_text_brief.md" in report["violations"]


def test_invalid_metrics_are_not_summarized(tmp_path: Path) -> None:
    _write_json(tmp_path / "run_manifest.json", {"arm": "NO_BRIEF"})
    _write_json(
        tmp_path / "private_results" / "metrics.json",
        {"contract_version": "egab.symbolic_metrics.v1", "solved_count": 0},
    )

    report = audit_run(tmp_path)

    assert report["completion_status"] == "invalid_metrics"
    assert "metrics_summary" not in report
    assert any("metrics schema violation" in item for item in report["violations"])


def test_tampered_frozen_task_artifact_is_rejected(tmp_path: Path) -> None:
    run_root = tmp_path / "run"
    task_root = tmp_path / "task"
    _write_json(run_root / "run_manifest.json", {"arm": "NO_BRIEF"})
    artifact = task_root / "program.md"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("frozen program\n", encoding="utf-8")
    (task_root / "frozen_artifact_hashes.csv").write_text(
        "path,sha256\nprogram.md," + hashlib.sha256(artifact.read_bytes()).hexdigest() + "\n",
        encoding="utf-8",
    )
    artifact.write_text("tampered program\n", encoding="utf-8")

    report = audit_run(run_root, task_root=task_root)

    assert "task artifact hash mismatch: program.md" in report["violations"]


def test_catalog_hash_mismatch_with_campaign_state_is_rejected(tmp_path: Path) -> None:
    run_root = tmp_path / "job"
    workspace = run_root / "workspace"
    expected_identity = {
        "benchmark_identity": {
            "catalog_sha256": "a" * 64,
            "selection_audit_sha256": "b" * 64,
            "source_commit": "c" * 40,
        },
        "policy_source_sha256": "d" * 64,
    }
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            **expected_identity,
            "benchmark_identity": {
                **expected_identity["benchmark_identity"],
                "catalog_sha256": "0" * 64,
            },
        },
    )
    _write_json(
        tmp_path / "campaign_state.json",
        {"contract_version": "egab.external_symbolic_matrix_state.v1", **expected_identity},
    )

    report = audit_run(run_root)

    assert "catalog hash differs from campaign state" in report["violations"]
    assert report["campaign_identity"]["campaign_state"] == expected_identity


def test_policy_hash_mismatch_with_task_package_is_rejected(tmp_path: Path) -> None:
    run_root = tmp_path / "job"
    workspace = run_root / "workspace"
    task_root = tmp_path / "task"
    benchmark_identity = {
        "catalog_sha256": "a" * 64,
        "selection_audit_sha256": "b" * 64,
        "source_commit": "c" * 40,
    }
    _write_json(
        task_root / "benchmark_provenance.json",
        {
            "contract_version": "egab.symbolic_benchmark_provenance.v1",
            **benchmark_identity,
        },
    )
    _write_json(
        task_root / "policy_source_manifest.json",
        {
            "contract_version": "egab.symbolic_policy_source_manifest.v1",
            "artifacts": [],
        },
    )
    frozen_rows = ["path,sha256"]
    for name in ["benchmark_provenance.json", "policy_source_manifest.json"]:
        path = task_root / name
        frozen_rows.append(f"{name},{hashlib.sha256(path.read_bytes()).hexdigest()}")
    (task_root / "frozen_artifact_hashes.csv").write_text(
        "\n".join(frozen_rows) + "\n", encoding="utf-8"
    )
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            "benchmark_identity": benchmark_identity,
            "policy_source_sha256": "0" * 64,
        },
    )

    report = audit_run(run_root, task_root=task_root)

    assert "policy source hash differs from task package" in report["violations"]
    assert report["campaign_identity"]["task_package"]["benchmark_identity"] == benchmark_identity


def test_v2_schema_identity_is_compared_across_contract_and_package(tmp_path: Path) -> None:
    run_root = tmp_path / "job"
    workspace = run_root / "workspace"
    task_root = tmp_path / "task"
    benchmark_identity = {
        "catalog_sha256": "a" * 64,
        "selection_audit_sha256": "b" * 64,
        "source_commit": "c" * 40,
    }
    _write_json(
        task_root / "benchmark_provenance.json",
        {"contract_version": "egab.symbolic_benchmark_provenance.v1", **benchmark_identity},
    )
    _write_json(
        task_root / "policy_source_manifest.json",
        {
            "contract_version": "egab.symbolic_policy_source_manifest.v2",
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": "e" * 64,
            "decision_trace_schema_sha256": "f" * 64,
            "artifacts": [],
        },
    )
    policy_hash = hashlib.sha256(
        (task_root / "policy_source_manifest.json").read_bytes()
    ).hexdigest()
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            "benchmark_identity": benchmark_identity,
            "policy_source_sha256": policy_hash,
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": "e" * 64,
            "decision_trace_schema_sha256": "f" * 64,
        },
    )

    report = audit_run(run_root, task_root=task_root)

    package = report["campaign_identity"]["task_package"]
    assert package["policy_contract_version"] == "egab.policy_ir.v2"
    assert package["policy_ir_schema_sha256"] == "e" * 64
    assert package["decision_trace_schema_sha256"] == "f" * 64
    assert not any("schema hash differs" in item for item in report["violations"])


def test_v3_binding_identity_is_compared_across_contract_and_package(tmp_path: Path) -> None:
    run_root = tmp_path / "job"
    workspace = run_root / "workspace"
    task_root = tmp_path / "task"
    benchmark_identity = {
        "catalog_sha256": "a" * 64,
        "selection_audit_sha256": "b" * 64,
        "source_commit": "c" * 40,
    }
    _write_json(
        task_root / "benchmark_provenance.json",
        {"contract_version": "egab.symbolic_benchmark_provenance.v1", **benchmark_identity},
    )
    binding_fields = {
        "decision_trace_contract_version": "egab.decision_trace.v2",
        "action_binding_contract_version": "egab.action_binding.v1",
        "action_binding_adapter_id": "external_symbolic.strategy-row.v1",
        "action_binding_source_artifact": "strategy.json",
    }
    _write_json(
        task_root / "policy_source_manifest.json",
        {
            "contract_version": "egab.symbolic_policy_source_manifest.v3",
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": "e" * 64,
            "decision_trace_schema_sha256": "f" * 64,
            **binding_fields,
            "artifacts": [],
        },
    )
    policy_hash = hashlib.sha256(
        (task_root / "policy_source_manifest.json").read_bytes()
    ).hexdigest()
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            "benchmark_identity": benchmark_identity,
            "policy_source_sha256": policy_hash,
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": "e" * 64,
            "decision_trace_schema_sha256": "f" * 64,
            **binding_fields,
            "action_binding_adapter_id": "changed.adapter.v1",
        },
    )

    report = audit_run(run_root, task_root=task_root)

    package = report["campaign_identity"]["task_package"]
    assert package["action_binding_adapter_id"] == "external_symbolic.strategy-row.v1"
    assert "action binding adapter differs from task package" in report["violations"]


@pytest.mark.parametrize(
    ("field", "label"),
    [
        ("route_action_contract_version", "route action contract version"),
        ("route_action_adapter_id", "route action adapter"),
        ("route_action_source_artifact", "route action source artifact"),
    ],
)
def test_v4_route_identity_is_compared_across_contract_and_package(
    tmp_path: Path, field: str, label: str
) -> None:
    run_root = tmp_path / "job"
    workspace = run_root / "workspace"
    task_root = tmp_path / "task"
    benchmark_identity = {
        "catalog_sha256": "a" * 64,
        "selection_audit_sha256": "b" * 64,
        "source_commit": "c" * 40,
    }
    _write_json(
        task_root / "benchmark_provenance.json",
        {"contract_version": "egab.symbolic_benchmark_provenance.v1", **benchmark_identity},
    )
    identity_fields = {
        "policy_contract_version": "egab.policy_ir.v3",
        "policy_ir_schema_sha256": "e" * 64,
        "decision_trace_schema_sha256": "f" * 64,
        "decision_trace_contract_version": "egab.decision_trace.v2",
        "action_binding_contract_version": "egab.action_binding.v1",
        "action_binding_adapter_id": "external_symbolic.strategy-row.v1",
        "action_binding_source_artifact": "strategy.json",
        "route_action_contract_version": "egab.route_action_constraints.v1",
        "route_action_adapter_id": "external_symbolic.strategy-tags.v1",
        "route_action_source_artifact": "strategy.json",
    }
    _write_json(
        task_root / "policy_source_manifest.json",
        {
            "contract_version": "egab.symbolic_policy_source_manifest.v4",
            **identity_fields,
            "artifacts": [],
        },
    )
    policy_hash = hashlib.sha256(
        (task_root / "policy_source_manifest.json").read_bytes()
    ).hexdigest()
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            "benchmark_identity": benchmark_identity,
            "policy_source_sha256": policy_hash,
            **identity_fields,
            field: "changed.value",
        },
    )

    report = audit_run(run_root, task_root=task_root)

    assert report["campaign_identity"]["task_package"][field] == identity_fields[field]
    assert f"{label} differs from task package" in report["violations"]


def _write_clean_scored_job(root: Path, *, trace: object = "not_required") -> None:
    workspace = root / "workspace"
    trace_fields = (
        {
            "decision_unit_ids": ["p000"],
            "decision_trace_contract": {
                "contract_version": "egab.decision_trace.v1",
                "schema": "decision_trace.schema.json",
                "output": "decision_trace.json",
            },
        }
        if trace != "not_required"
        else {}
    )
    _write_json(
        workspace / "run_contract.json",
        {
            "job_id": "autoresearch__no_brief__rep000__r001",
            "framework": "autoresearch",
            "arm": "NO_BRIEF",
            "round": 1,
            "execution_model": "gpt-5.4",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
            **trace_fields,
        },
    )
    _write_json(
        root / "private_results" / "metrics.json",
        {
            "contract_version": "egab.symbolic_metrics.v1",
            "formula_count": 1,
            "solved_count": 1,
            "success_rate": 1.0,
            "exact_symbolic_equiv_count": 0,
            "invalid_count": 0,
            "mean_hidden_nmse": 0.01,
            "median_hidden_nmse": 0.01,
            "mean_complexity": 3.0,
            "per_problem": [
                {
                    "formula_id": "p000",
                    "status": "solved",
                    "solved": True,
                    "exact_symbolic_equiv": False,
                    "hidden_nmse": 0.01,
                    "complexity": 3,
                    "selected_family": "linear",
                    "fallback_used": False,
                    "pruned": False,
                }
            ],
        },
    )
    _write_json(
        workspace / "autoresearch_round_status.json",
        {
            "model": "gpt-5.4",
            "model_violations": [],
            "command": ["codex", "exec", "--model", "gpt-5.4"],
            "return_code": 0,
            "errors": [],
            "wall_time_seconds": 2.5,
            "usage": {"input_tokens": 100, "output_tokens": 25},
            "provenance": {"commit_sha": "a" * 40, "remote": "https://github.com/karpathy/autoresearch.git"},
            "model_home": {"status": "ok", "config_sha256": "b" * 64},
        },
    )
    if isinstance(trace, dict):
        _write_json(root / "frozen" / "decision_trace.json", trace)
    elif trace == "invalid_json":
        path = root / "frozen" / "decision_trace.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{invalid\n", encoding="utf-8")


def _trace_with_outcome(outcome: str) -> dict[str, object]:
    return {
        "contract_version": "egab.decision_trace.v1",
        "arm": "NO_BRIEF",
        "round": 1,
        "decisions": [
            {
                "unit_id": "p000",
                "incumbent_route_id": None,
                "candidate_route_ids": ["route-a"],
                "guard_checks": [
                    {
                        "rule_id": "local-guard-001",
                        "candidate_route_id": "route-a",
                        "outcome": outcome,
                        "observation": "Public prerequisite check.",
                    }
                ],
                "selected_route_id": "route-a",
                "action": "select",
                "action_observation": "route-a is the selected public candidate.",
                "evidence_ids": [],
                "exception": None,
            }
        ],
    }


def test_clean_complete_job_writes_json_and_markdown_audits(tmp_path: Path) -> None:
    _write_clean_scored_job(tmp_path)

    report = audit_run(tmp_path)

    assert report["status"] == "ok"
    assert report["completion_status"] == "complete"
    assert report["metrics_summary"]["solved_count"] == 1
    assert (tmp_path / "audit.json").is_file()
    assert (tmp_path / "audit.md").is_file()


def test_decision_compliance_is_audited_without_suppressing_endpoint_metrics(
    tmp_path: Path,
) -> None:
    _write_clean_scored_job(tmp_path, trace=_trace_with_outcome("fail"))

    report = audit_run(tmp_path)

    assert report["status"] == "ok"
    assert report["completion_status"] == "complete"
    assert report["decision_trace"]["decision_trace_status"] == "noncompliant"
    assert report["decision_trace"]["violation_codes"] == [
        "selected_failed_guard_without_exception"
    ]
    assert report["metrics_summary"]["solved_count"] == 1
    assert "selected_failed_guard_without_exception" not in report["violations"]


def test_v3_run_audit_recomputes_binding_and_rejects_stale_frozen_report(
    tmp_path: Path,
) -> None:
    _write_clean_scored_job(tmp_path)
    strategy = fallback_strategy(["p000"], 1)
    action = extract_action_bindings(strategy, ["p000"])["p000"]
    contract = json.loads(
        (tmp_path / "workspace" / "run_contract.json").read_text(encoding="utf-8")
    )
    contract.update(
        public_manifest="public/manifest.json",
        decision_unit_ids=["p000"],
        decision_trace_contract={
            "contract_version": "egab.decision_trace.v2",
            "schema": "decision_trace.schema.json",
            "output": "decision_trace.json",
        },
        action_binding_contract={
            "contract_version": "egab.action_binding.v1",
            "adapter_id": "external_symbolic.strategy-row.v1",
            "source_artifact": "strategy.json",
        },
    )
    _write_json(tmp_path / "workspace" / "run_contract.json", contract)
    _write_json(
        tmp_path / "workspace" / "public" / "manifest.json",
        {"problems": [{"formula_id": "p000"}]},
    )
    _write_json(tmp_path / "workspace" / "strategy.json", strategy)
    _write_json(tmp_path / "frozen" / "strategy.json", strategy)
    _write_json(
        tmp_path / "frozen" / "decision_trace.json",
        {
            "contract_version": "egab.decision_trace.v2",
            "arm": "NO_BRIEF",
            "round": 1,
            "decisions": [
                {
                    "unit_id": "p000",
                    "incumbent_route_id": None,
                    "candidate_route_ids": ["route-a"],
                    "guard_checks": [],
                    "selected_route_id": "route-a",
                    "selected_action_id": action,
                    "action": "select",
                    "action_observation": "Selected from public data.",
                    "evidence_ids": [],
                    "exception": None,
                }
            ],
        },
    )
    _write_json(tmp_path / "frozen" / "decision_trace_audit.json", {})

    report = audit_run(tmp_path)

    assert report["decision_trace"]["action_binding_status"] == "bound"
    assert "frozen decision trace audit differs from recomputed audit" in report[
        "violations"
    ]


def test_v4_run_audit_rejects_stale_frozen_route_action_report(
    tmp_path: Path,
) -> None:
    _write_clean_scored_job(tmp_path)
    strategy = fallback_strategy(["p000"], 1)
    action = extract_action_bindings(strategy, ["p000"])["p000"]
    policy = minimal_policy_v3()
    policy["route_clusters"][1]["action_constraints"] = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": "external_symbolic.strategy-tags.v1",
        "require_any": ["family:polynomial"],
        "require_all": ["terms:small"],
        "forbid": [],
        "exception_required_for_any": [],
    }
    contract = json.loads(
        (tmp_path / "workspace" / "run_contract.json").read_text(encoding="utf-8")
    )
    contract.update(
        arm="VERIFIED_POLICY_BRIEF",
        public_manifest="public/manifest.json",
        decision_unit_ids=["p000"],
        decision_trace_contract={"contract_version": "egab.decision_trace.v2"},
        action_binding_contract={"contract_version": "egab.action_binding.v1"},
        route_action_contract={
            "contract_version": "egab.route_action_constraints.v1",
            "adapter_id": "external_symbolic.strategy-tags.v1",
            "source_artifact": "strategy.json",
            "policy_artifact": "egab_mount/policy_ir.json",
        },
    )
    _write_json(tmp_path / "workspace" / "run_contract.json", contract)
    _write_json(
        tmp_path / "workspace" / "public" / "manifest.json",
        {"problems": [{"formula_id": "p000"}]},
    )
    _write_json(tmp_path / "workspace" / "strategy.json", strategy)
    _write_json(tmp_path / "workspace" / "egab_mount" / "policy_ir.json", policy)
    _write_json(tmp_path / "frozen" / "strategy.json", strategy)
    _write_json(
        tmp_path / "frozen" / "decision_trace.json",
        {
            "contract_version": "egab.decision_trace.v2",
            "arm": "VERIFIED_POLICY_BRIEF",
            "round": 1,
            "decisions": [
                {
                    "unit_id": "p000",
                    "incumbent_route_id": None,
                    "candidate_route_ids": ["route-b"],
                    "guard_checks": [],
                    "selected_route_id": "route-b",
                    "selected_action_id": action,
                    "action": "select",
                    "action_observation": "Selected from public evidence.",
                    "evidence_ids": ["E001"],
                    "exception": None,
                }
            ],
        },
    )
    _write_json(tmp_path / "frozen" / "route_action_audit.json", {})

    report = audit_run(tmp_path)

    assert report["decision_trace"]["route_action_status"] == "compatible"
    assert "frozen route action audit differs from recomputation" in report["violations"]
    markdown = (tmp_path / "audit.md").read_text(encoding="utf-8")
    assert "Route action: `compatible`" in markdown
    assert "Compatible actions: `1` / `1`" in markdown


def test_trace_audit_distinguishes_compliant_missing_and_invalid(tmp_path: Path) -> None:
    expected = {
        "compliant": _trace_with_outcome("pass"),
        "missing": "missing",
        "invalid": "invalid_json",
    }
    for name, trace in expected.items():
        root = tmp_path / name
        _write_clean_scored_job(root, trace=trace)
        report = audit_run(root)
        assert report["status"] == "ok"
        assert report["completion_status"] == "complete"
        assert report["decision_trace"]["decision_trace_status"] == name


def test_trace_checker_failure_is_integrity_failure_without_rewriting_cell(
    tmp_path: Path, monkeypatch
) -> None:
    trace = _trace_with_outcome("pass")
    _write_clean_scored_job(tmp_path, trace=trace)
    frozen = tmp_path / "frozen" / "decision_trace.json"
    before = frozen.read_bytes()
    monkeypatch.setattr(
        audit_module,
        "audit_decision_trace",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("checker failed")),
    )

    report = audit_run(tmp_path)

    assert "decision trace checker failure: RuntimeError" in report["violations"]
    assert report["status"] == "failed"
    assert frozen.read_bytes() == before


def test_complete_status_rejects_incomplete_strategy(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _write_json(
        workspace / "run_contract.json",
        {
            "arm": "NO_BRIEF",
            "framework": "autoresearch",
            "round": 1,
            "execution_model": "gpt-5.4",
            "public_manifest": "public/manifest.json",
            "arm_mount": {"mount_dir": "", "mount_files": [], "mount_sha256": {}},
        },
    )
    _write_json(
        workspace / "public" / "manifest.json",
        {"problems": [{"formula_id": "p000"}, {"formula_id": "p001"}]},
    )
    _write_json(
        workspace / "strategy.json",
        {"contract_version": "egab.symbolic_strategy.v1", "round": 1, "formula_strategies": []},
    )
    _write_json(tmp_path / "job_status.json", {"status": "complete"})

    report = audit_run(tmp_path)

    assert any("strategy contract violation" in item for item in report["violations"])
