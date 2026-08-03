#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import tempfile

import egab


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def write_verified_policy_bundle(task_root: Path) -> None:
    task_root.mkdir(parents=True, exist_ok=True)
    (task_root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Machine-readable route policy: `policy_ir.json`.\n\n"
        "## Strong route plan\n\n"
        "### Primary route\n\n"
        "Evidence IDs: E_ROUTE\n",
        encoding="utf-8",
    )
    (task_root / "evidence_registry.json").write_text(
        json.dumps(
            [{"evidence_id": "E_ROUTE", "title": "route evidence", "source": "arxiv"}],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve benchmark under equal budget.",
                "evidence_cards": [{"evidence_id": "E_ROUTE"}],
                "route_clusters": [{"family": "route_family", "supporting_evidence_ids": ["E_ROUTE"]}],
                "review_actions": {},
                "route_taxonomy": {
                    "mode": "dynamic_task_derived",
                    "lm_domain_pack_used": False,
                    "route_families": {"route_family": "Route family"},
                },
                "pivot_rules": ["pivot after invalid route"],
                "avoid_list": ["do not change evaluator"],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False, "reason": ""},
                "generated_artifacts": {"agent_brief": "agent_brief.md"},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_cli_version() -> None:
    completed = run_cli("--version")

    assert completed.returncode == 0
    assert "egab 0.1.0" in completed.stdout


def test_cli_lists_commands() -> None:
    completed = run_cli("doctor")

    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["commands"]["validate"] == "scripts/validate_egab_contracts.py"
    assert payload["commands"]["safety"] == "scripts/check_release_safety.py"
    assert payload["commands"]["process-metrics"] == "scripts/aggregate_process_metrics.py"
    assert payload["commands"]["endpoint-metrics"] == "scripts/aggregate_endpoint_metrics.py"
    assert payload["commands"]["target-metrics"] == "scripts/aggregate_target_metrics.py"
    assert payload["commands"]["compare"] == "scripts/compare_matched_arms.py"
    assert payload["commands"]["report"] == "scripts/generate_experiment_report.py"
    assert payload["commands"]["diagnose"] == "scripts/diagnose_egab_failures.py"
    assert payload["commands"]["protocol"] == "scripts/generate_experiment_protocol.py"
    assert payload["commands"]["arm-artifacts"] == "scripts/generate_arm_artifacts.py"
    assert payload["commands"]["artifact-contract"] == "scripts/check_artifact_contract.py"
    assert payload["commands"]["benchmarks"] == "scripts/plan_research_agent_benchmarks.py"
    assert payload["commands"]["benchmark-matrix"] == "scripts/generate_benchmark_run_matrix.py"
    assert payload["commands"]["benchmark-mounts"] == "scripts/prepare_benchmark_arm_mounts.py"
    assert payload["commands"]["benchmark-launch"] == "scripts/generate_benchmark_launch_plan.py"
    assert payload["commands"]["patch-mlagentbench"] == "scripts/patch_mlagentbench_for_egab.py"
    assert payload["commands"]["mlagentbench-trace-audit"] == "scripts/audit_mlagentbench_traces.py"
    assert payload["commands"]["trace-replay"] == "scripts/replay_trace_brief_compiler.py"
    assert payload["commands"]["brief-quality"] == "scripts/evaluate_agent_brief_quality.py"
    assert payload["commands"]["retrieval-quality"] == "scripts/evaluate_retrieval_quality_gate.py"
    assert payload["commands"]["pipeline-gate"] == "scripts/run_pipeline_gate.py"
    assert payload["commands"]["batch-gate"] == "scripts/run_batch_pipeline_gate.py"
    assert payload["commands"]["multiv1-generate"] == "scripts/run_multiv1_prior_compiler.py"
    assert payload["commands"]["multiv1-compile"] == "scripts/multiv1_prior.py"
    assert payload["config"]["repair_templates"]["status"] == "ok"
    assert payload["config"]["repair_templates"]["path"].replace("\\", "/").endswith("configs/repair_templates.json")
    assert payload["config"]["repair_templates"]["template_count"] == 23
    assert payload["config"]["repair_templates"]["warnings"] == []
    assert payload["config"]["missing_check_registry"]["status"] == "ok"
    assert payload["config"]["missing_check_registry"]["path"].replace("\\", "/").endswith("configs/missing_check_registry.json")
    assert payload["config"]["missing_check_registry"]["recommended_key_count"] == 23
    assert payload["environment"]["module_path"].endswith("egab.py")
    assert payload["environment"]["console_command"] in {"available", "not_on_path"}
    assert payload["environment"]["console_root_match"] in {True, False, None}


def test_cli_registers_external_symbolic_commands() -> None:
    expected = {
        "symbolic-catalog-audit": "scripts/external_symbolic_sources.py",
        "symbolic-catalog-calibrate": "scripts/calibrate_external_symbolic_catalog.py",
        "symbolic-prepare": "scripts/prepare_external_symbolic_task.py",
        "symbolic-run": "scripts/run_external_symbolic_matrix.py",
        "symbolic-audit": "scripts/audit_external_symbolic_run.py",
        "symbolic-analyze": "scripts/analyze_external_symbolic_experiment.py",
        "model-contract": "scripts/check_model_contract.py",
    }

    assert {name: egab.COMMANDS.get(name) for name in expected} == expected
    completed = run_cli("doctor")
    assert completed.returncode == 0
    assert all(json.loads(completed.stdout)["commands"].get(name) == path for name, path in expected.items())


def test_cli_registers_decision_audit() -> None:
    assert egab.COMMANDS.get("decision-audit") == "scripts/decision_protocol.py"

    completed = run_cli("decision-audit", "--help")

    assert completed.returncode == 0
    assert "--trace" in completed.stdout
    assert "--run-contract" in completed.stdout


def test_external_symbolic_command_help_entrypoints_execute() -> None:
    for command in [
        "symbolic-catalog-audit",
        "symbolic-catalog-calibrate",
        "symbolic-prepare",
        "symbolic-run",
        "symbolic-audit",
        "symbolic-analyze",
        "model-contract",
    ]:
        completed = run_cli(command, "--help")
        assert completed.returncode == 0, f"{command}: {completed.stderr}"
        assert "usage:" in completed.stdout.lower(), f"{command}: empty help output"

    prepare_help = run_cli("symbolic-prepare", "--help").stdout
    for option in ["--source-catalog", "--policy-source", "--pilot-count", "--paper-count"]:
        assert option in prepare_help


def test_missing_check_registry_status_rejects_empty_and_duplicate_keys(tmp_path: Path) -> None:
    registry = tmp_path / "missing_check_registry.json"
    registry.write_text(
        json.dumps({"recommended_repair_template_keys": ["good_rounds", "", "good_rounds"]}),
        encoding="utf-8",
    )

    payload = egab.missing_check_registry_status(registry)

    assert payload["status"] == "invalid_schema"
    assert payload["recommended_key_count"] == 3
    assert "empty recommended repair template key" in payload["findings"]
    assert "duplicate recommended repair template key: good_rounds" in payload["findings"]


def test_cli_datasets_writes_dataset_suite() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        output_dir = Path(tmpdir) / "suite"

        completed = run_cli("datasets", "--output-dir", str(output_dir))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert Path(payload["dataset_suite_json"]).is_file()
        assert Path(payload["dataset_suite_md"]).is_file()

        suite = json.loads((output_dir / "dataset_suite.json").read_text(encoding="utf-8"))
        cards = {card["dataset_id"]: card for card in suite["datasets"]}
        assert set(cards) == {
            "internal_traces",
            "qasper",
            "scitldr",
            "litqa2",
            "autoresearchbench",
            "autosdt5k",
            "autosota_transfer",
        }
        assert cards["internal_traces"]["role"] == "project_native_trace"
        assert cards["qasper"]["role"] == "evidence_grounded_qa"
        assert cards["scitldr"]["role"] == "scientific_compression"
        assert cards["autosota_transfer"]["role"] == "downstream_transfer"


def test_cli_forwards_validate_help() -> None:
    completed = run_cli("validate", "--help")

    assert completed.returncode == 0
    assert "Validate EGAB versioned artifact contracts." in completed.stdout
    assert "--policy-ir" in completed.stdout


def test_cli_forwards_safety_check() -> None:
    completed = run_cli("safety")

    assert completed.returncode == 0
    assert "Release safety check passed" in completed.stdout


def test_cli_init_creates_task_template() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "demo-task"
        completed = run_cli(
            "init",
            str(task_root),
            "--objective",
            "Improve a synthetic benchmark.",
            "--decision",
            "Choose evidence-grounded route priors.",
            "--benchmark",
            "SyntheticBench",
            "--metric",
            "score",
            "--budget",
            "5 rounds",
            "--allowed-edit",
            "model.py",
            "--forbidden-edit",
            "evaluator.py",
        )

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "initialized"
        assert (task_root / "task_context.json").is_file()
        assert (task_root / "project_context.md").is_file()
        assert (task_root / "memo_for_review.md").is_file()
        task_context = json.loads((task_root / "task_context.json").read_text(encoding="utf-8"))
        assert task_context["task_objective"] == "Improve a synthetic benchmark."
        assert task_context["decision"] == "Choose evidence-grounded route priors."
        assert task_context["benchmark"] == "SyntheticBench"
        assert task_context["metric"] == "score"
        assert task_context["budget"] == "5 rounds"
    assert task_context["allowed_edits"] == ["model.py"]
    assert task_context["forbidden_edits"] == ["evaluator.py"]


def test_cli_verify_checks_policy_bundle() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "treatment"
        write_verified_policy_bundle(task_root)

        completed = run_cli("verify", str(task_root))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert payload["route_cluster_count"] == 1


def test_cli_preflight_accepts_isolated_control_and_verified_treatment() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        control.mkdir()
        write_verified_policy_bundle(treatment)

        completed = run_cli("preflight", "--control", str(control), "--treatment", str(treatment))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert payload["control"]["status"] == "ok"
        assert payload["treatment"]["status"] == "ok"


def test_cli_preflight_writes_output_report() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        output = root / "preflight_report.json"
        control.mkdir()
        write_verified_policy_bundle(treatment)

        completed = run_cli(
            "preflight",
            "--control",
            str(control),
            "--treatment",
            str(treatment),
            "--output",
            str(output),
        )

        assert completed.returncode == 0, completed.stderr
        assert output.is_file()
        stdout_payload = json.loads(completed.stdout)
        file_payload = json.loads(output.read_text(encoding="utf-8"))
        assert stdout_payload == file_payload
        assert file_payload["status"] == "ok"
        assert file_payload["report_path"] == str(output.resolve())
        assert file_payload["command"]["control"] == str(control.resolve())
        assert file_payload["command"]["treatment"] == str(treatment.resolve())


def test_cli_preflight_rejects_control_with_egab_artifacts() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        write_verified_policy_bundle(control)
        write_verified_policy_bundle(treatment)

        completed = run_cli("preflight", "--control", str(control), "--treatment", str(treatment))

        assert completed.returncode == 1
        payload = json.loads(completed.stdout)
        assert payload["status"] == "failed"
        assert any("control arm must not contain EGAB artifact" in error for error in payload["errors"])
