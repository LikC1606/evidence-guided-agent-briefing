#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

from scripts.run_deepscientist_outcome_run import (
    ARM_OPTIONAL_FILES,
    ARM_REQUIRED_FILES,
    MAX_QUEST_ID_LENGTH,
    apply_cuda_runtime_env,
    apply_runner_binary_env,
    configure_deepscientist_runner,
    cuda_device_validation_error,
    default_deepscientist_repo,
    default_quest_id,
    live_execution_contract_errors,
    render_message,
    resolve_deepscientist_import_root,
    run_command_until_outcome,
    runner_env_key,
)


def test_free_text_provenance_is_optional_and_auditable() -> None:
    assert "evidence_provenance.json" in ARM_OPTIONAL_FILES["FREE_TEXT_BRIEF"]
    assert "evidence_provenance.json" not in ARM_OPTIONAL_FILES["NO_BRIEF"]


def test_article_order_arms_have_isolated_artifact_contracts() -> None:
    assert ARM_REQUIRED_FILES["NO_TEXT"] == []
    assert ARM_REQUIRED_FILES["ARTICLE"] == ["article.txt"]
    assert ARM_REQUIRED_FILES["REVERSE_TEXT"] == ["route_brief.md"]
    assert ARM_REQUIRED_FILES["RANDOM_TEXT"] == ["route_brief.md"]


def test_article_order_messages_name_only_the_mounted_surface() -> None:
    article = render_message(
        arm="ARTICLE",
        budget="one baseline plus two candidates",
        device="cpu",
        task_context={"metric": "roc_auc", "allowed_edits": ["candidate.json"]},
        copied_artifacts=["article.txt"],
        max_evaluations=3,
    )
    random_text = render_message(
        arm="RANDOM_TEXT",
        budget="one baseline plus two candidates",
        device="cpu",
        task_context={"metric": "roc_auc", "allowed_edits": ["candidate.json"]},
        copied_artifacts=["route_brief.md"],
        max_evaluations=3,
    )
    assert "paper only" in article
    assert "route_brief.md" in random_text
    assert "presented order" in random_text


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


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def evidence_mechanism_card(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.evidence_mechanism_card.v1",
        "evidence_id": evidence_id,
        "evidence_type": "support",
        "source": "test_fixture",
        "title": "Algorithmic route evidence",
        "source_kind": "test_fixture",
        "route_families": ["algorithmic_route"],
        "mechanisms": ["algorithm_or_heuristic"],
        "mechanism_evidence": [
            {
                "mechanism": "algorithm_or_heuristic",
                "support_level": "explicit_route_family_spec",
                "evidence": ["algorithmic route changes benchmark behavior"],
            }
        ],
        "applicability_conditions": ["Metric, budget, and edit surface match the task contract."],
        "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
        "edit_surface_hint": "model.py",
        "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
        "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
    }


def route_evidence_mechanism_binding(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.route_evidence_mechanism_binding.v1",
        "route_id": "algorithmic_route_0",
        "rank": 1,
        "family": "algorithmic_route",
        "label": "Algorithmic route",
        "supporting_evidence_ids": [evidence_id],
        "route_mechanisms": ["algorithm_or_heuristic"],
        "linked_mechanisms": ["algorithm_or_heuristic"],
        "evidence_links": [
            {
                "evidence_id": evidence_id,
                "status": "linked",
                "mechanisms": ["algorithm_or_heuristic"],
                "matched_route_mechanisms": ["algorithm_or_heuristic"],
                "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
                "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
            }
        ],
        "status": "ok",
        "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
    }


def route_execution_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.route_execution_contract.v1",
        "required_execution_mode": "artifact_backed_experiment",
        "required_artifacts": ["implementation_trace.md", "validation_report.json", "result_summary.json"],
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
            ],
        },
        "forbidden_shortcuts": [
            "Do not claim the preferred route was executed unless the required artifacts exist.",
            "Do not change evaluator, data, metric parser, budget, or hidden-reference access rules.",
        ],
    }


def valid_policy_ir() -> dict[str, object]:
    return {
        "contract_version": "egab.policy_ir.v1",
        "task": "Improve the synthetic benchmark.",
        "evidence_cards": [{"evidence_id": "E_ROUTE"}],
        "evidence_mechanism_cards": [evidence_mechanism_card("E_ROUTE")],
        "route_evidence_mechanism_bindings": [route_evidence_mechanism_binding("E_ROUTE")],
        "route_clusters": [
            {
                "family": "algorithmic_route",
                "supporting_evidence_ids": ["E_ROUTE"],
                "mechanisms": ["algorithm_or_heuristic"],
                "mechanism_evidence": [
                    {
                        "mechanism": "algorithm_or_heuristic",
                        "support_level": "explicit_route_family_spec",
                        "evidence": ["algorithmic route changes benchmark behavior"],
                    }
                ],
                "execution_contract": route_execution_contract(),
            }
        ],
        "review_actions": {},
        "route_taxonomy": {
            "mode": "dynamic_task_derived",
            "lm_domain_pack_used": False,
            "route_families": {"algorithmic_route": "Algorithmic route"},
        },
        "pivot_rules": ["pivot after invalid route"],
        "avoid_list": ["do not change evaluator"],
        "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
        "abstention": {"no_strong_route_available": False, "reason": ""},
        "generated_artifacts": {"agent_brief": "agent_brief.md", "evidence_mechanism_cards": "evidence_mechanism_cards.json"},
    }


def make_task(task_root: Path) -> None:
    task_root.mkdir(parents=True)
    write_json(
        task_root / "task_context.json",
        {
            "task": "Synthetic benchmark",
            "task_objective": "Improve the synthetic benchmark.",
            "metric": "score",
            "metric_direction": "max",
            "budget": "50 rounds",
            "allowed_edits": ["model.py"],
            "forbidden_edits": ["evaluator.py"],
            "success_rule": "Maximize score under equal budget.",
        },
    )
    (task_root / "model.py").write_text("score = 0\n", encoding="utf-8")
    (task_root / "README.md").write_text("Synthetic task.\n", encoding="utf-8")


def test_default_quest_id_is_short_stable_and_arm_specific() -> None:
    run_id = (
        "execution-mode-lm-training-domain-pack-lm-static-pack-metric-direction-lower__"
        "outcome-001__deepscientist-aisb-v0-0-1-t3__"
        "efficientqat-low-bit-llm-quantization-aware-training__no_brief__seed2"
    )

    quest_id = default_quest_id(run_id, "NO_BRIEF", 2)

    assert len(quest_id) <= MAX_QUEST_ID_LENGTH
    assert quest_id == default_quest_id(run_id, "NO_BRIEF", 2)
    assert "no-brief" in quest_id
    assert quest_id != default_quest_id(run_id.replace("no_brief", "free_text_brief"), "FREE_TEXT_BRIEF", 2)


def test_apply_runner_binary_env_sets_deepscientist_override(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    binary.chmod(0o755)
    env = {"PATH": "/usr/bin"}

    selected = apply_runner_binary_env(env, runner="codex", runner_binary=binary)

    assert selected == str(binary.resolve())
    assert runner_env_key("codex") == "DS_CODEX_BINARY"
    assert env["DS_CODEX_BINARY"] == str(binary.resolve())
    assert env["PATH"].startswith(str(tmp_path.resolve()))


def test_apply_runner_binary_env_preserves_symlink_parent_on_path(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    real_dir = tmp_path / "lib" / "codex" / "bin"
    bin_dir.mkdir(parents=True)
    real_dir.mkdir(parents=True)
    real_binary = real_dir / "codex.js"
    real_binary.write_text("#!/usr/bin/env node\n", encoding="utf-8")
    real_binary.chmod(0o755)
    symlink = bin_dir / "codex"
    symlink.symlink_to(real_binary)
    env = {"PATH": "/usr/bin"}

    selected = apply_runner_binary_env(env, runner="codex", runner_binary=symlink)

    assert selected == str(symlink.absolute())
    assert env["DS_CODEX_BINARY"] == str(symlink.absolute())
    assert env["PATH"].split(":")[0] == str(bin_dir.absolute())


def test_apply_cuda_runtime_env_sets_local_cache_and_preload(tmp_path: Path, monkeypatch) -> None:
    driver_dir = tmp_path / "driver"
    driver_dir.mkdir()
    libcuda = driver_dir / "libcuda.so.1"
    libcuda.write_text("", encoding="utf-8")
    workspace = tmp_path / "run"
    env = {"LD_PRELOAD": "/existing.so", "LD_LIBRARY_PATH": "/usr/lib"}
    monkeypatch.setenv("EGAB_CUDA_PRELOAD_LIBRARY", str(libcuda))

    summary = apply_cuda_runtime_env(env, workspace=workspace)

    assert env["TRITON_CACHE_DIR"] == str(workspace / ".triton_cache")
    assert (workspace / ".triton_cache").is_dir()
    assert env["LD_PRELOAD"].split()[0] == str(libcuda.resolve())
    assert env["LD_PRELOAD"].split()[1] == "/existing.so"
    assert env["LD_LIBRARY_PATH"].split(":")[0] == str(driver_dir.resolve())
    assert summary["triton_cache_dir"] == str(workspace / ".triton_cache")
    assert summary["cuda_preload_library"] == str(libcuda.resolve())


def test_cuda_device_validation_rejects_invisible_numeric_device() -> None:
    assert cuda_device_validation_error("1", 2) == ""
    assert "assigned CUDA device 2 is not visible" in cuda_device_validation_error("2", 2)
    assert cuda_device_validation_error("cuda:0", 2) == ""
    assert cuda_device_validation_error("0", None) == ""


def test_live_execution_requires_explicit_model_and_budget() -> None:
    errors = live_execution_contract_errors(Namespace(model="inherit", max_evaluations=0))

    assert any("explicit non-inherit --model" in error for error in errors)
    assert any("positive --max-evaluations" in error for error in errors)
    assert live_execution_contract_errors(Namespace(model="gpt-test-fixed", max_evaluations=3)) == []


def test_message_counts_only_successful_evaluation_records() -> None:
    message = render_message(
        arm="NO_BRIEF",
        budget="one baseline plus two candidates",
        device="cpu",
        task_context={"metric": "score", "allowed_edits": ["candidate.json"]},
        copied_artifacts=[],
        max_evaluations=3,
    )

    assert "evaluation_history.jsonl" in message
    assert "appends no record and does not consume the budget" in message
    assert "change exactly one allowed field" in message


def test_free_text_message_requires_source_timestamp_provenance_trace() -> None:
    message = render_message(
        arm="FREE_TEXT_BRIEF",
        budget="one baseline plus two candidates",
        device="cpu",
        task_context={"metric": "roc_auc", "allowed_edits": ["candidate.json"]},
        copied_artifacts=["free_text_brief.md", "evidence_provenance.json"],
        max_evaluations=3,
    )

    assert "Read `egab_input/evidence_provenance.json` exactly once" in message
    assert "publication timestamp as provenance evidence" in message
    assert "Name both `free_text_brief.md` and `evidence_provenance.json`" in message
    assert "title, authors, version, timestamp, and abstract summary when present" in message


def test_live_execution_rejects_missing_benchmark_python(tmp_path: Path) -> None:
    errors = live_execution_contract_errors(
        Namespace(
            model="gpt-test-fixed",
            max_evaluations=3,
            benchmark_python=tmp_path / "missing-python",
        )
    )

    assert any("benchmark Python executable does not exist" in error for error in errors)


def test_resolve_deepscientist_import_root_prefers_source_checkout(tmp_path: Path) -> None:
    cli = tmp_path / "src" / "deepscientist" / "cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text("", encoding="utf-8")

    assert resolve_deepscientist_import_root(tmp_path) == tmp_path / "src"


def test_default_deepscientist_repo_resolves_npm_source_tree(tmp_path: Path, monkeypatch) -> None:
    node_root = tmp_path / "node"
    launcher = node_root / "bin" / "ds"
    cli = node_root / "lib" / "node_modules" / "@researai" / "deepscientist" / "src" / "deepscientist" / "cli.py"
    launcher.parent.mkdir(parents=True)
    cli.parent.mkdir(parents=True)
    launcher.write_text("", encoding="utf-8")
    cli.write_text("", encoding="utf-8")
    monkeypatch.delenv("DEEPSCIENTIST_REPO", raising=False)
    monkeypatch.setattr("scripts.run_deepscientist_outcome_run.shutil.which", lambda name: str(launcher))

    assert default_deepscientist_repo() == node_root / "lib" / "node_modules" / "@researai" / "deepscientist"


def test_configure_deepscientist_runner_freezes_model_and_effort(tmp_path: Path) -> None:
    config = tmp_path / "config" / "runners.yaml"
    config.parent.mkdir()
    config.write_text("codex:\n  enabled: true\n  model: inherit\n  model_reasoning_effort: xhigh\n", encoding="utf-8")

    result = configure_deepscientist_runner(tmp_path, "codex", "gpt-fixed", "low")

    assert result == config
    assert "model: gpt-fixed" in config.read_text(encoding="utf-8")
    assert "model_reasoning_effort: low" in config.read_text(encoding="utf-8")


def test_run_command_until_outcome_terminates_stuck_post_outcome_stage(tmp_path: Path) -> None:
    outcome = tmp_path / "outcome_result.json"
    log = tmp_path / "run.log"
    command = [
        sys.executable,
        "-c",
        (
            "from pathlib import Path; import time; "
            f"Path({str(outcome)!r}).write_text('{{}}'); time.sleep(30)"
        ),
    ]

    result = run_command_until_outcome(
        command,
        cwd=tmp_path,
        env=dict(os.environ),
        log_path=log,
        outcome_path=outcome,
        post_outcome_grace_seconds=0.1,
    )

    assert result["terminated_after_outcome"] is True
    assert result["outcome_detected"] is True
    assert outcome.is_file()
    assert "terminated_after_outcome: true" in log.read_text(encoding="utf-8")


def test_deepscientist_outcome_run_dry_run_prepares_verified_inputs(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    (task_root / "README.md").write_text(
        "Synthetic task using /missing/model/checkpoint; paper at https://example.com/abs/123.\n",
        encoding="utf-8",
    )
    (task_root / "output").mkdir()
    (task_root / "output" / "old.log").write_text("historical score: 1\n", encoding="utf-8")
    (workspace / "agent_brief.md").write_text("# Agent brief\n", encoding="utf-8")
    write_json(workspace / "policy_ir.json", valid_policy_ir())
    write_json(
        workspace / "egab_mount_audit.json",
        {
            "contract_version": "egab.outcome_arm_artifacts.v1",
            "selected_agent_brief_candidate": {
                "present": True,
                "status": "ok",
                "selected_candidate_id": "balanced_execution_packet",
                "future_only_repair_spec_audit": {
                    "action_count": 1,
                    "spec_count": 1,
                    "required_fields_present": True,
                    "missing_fields": [],
                    "validation_gates": ["validate_policy_ir"],
                },
            },
        },
    )

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "VERIFIED_POLICY_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_verified",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    input_root = Path(payload["input_root"])
    assert (input_root / "benchmark" / "model.py").is_file()
    assert not (input_root / "benchmark" / "agent_brief.md").exists()
    assert (input_root / "benchmark" / "egab_input" / "agent_brief.md").is_file()
    assert (input_root / "benchmark" / "egab_input" / "policy_ir.json").is_file()
    assert not (input_root / "benchmark" / "egab_input" / "egab_mount_audit.json").exists()
    probe = json.loads((input_root / "pre_run_readiness.json").read_text(encoding="utf-8"))
    assert probe["contract_version"] == "egab.deepscientist_pre_run_readiness.v1"
    assert probe["status"] in {"ok", "warn"}
    assert probe["pre_existing_outputs"]["file_count_sampled"] == 1
    assert probe["missing_absolute_path_references"][0]["path"] == "/missing/model/checkpoint"
    assert all(row["path"] != "/example.com/abs/123" for row in probe["missing_absolute_path_references"])
    message = (input_root / "deepscientist_message.md").read_text(encoding="utf-8")
    assert "read `egab_input/agent_brief.md`" in message
    assert "Pre-run readiness probe: `pre_run_readiness.json`" in message
    assert "Missing absolute path reference count: 1" in message
    assert "resolve required baseline assets and model/data paths inside this quest" in message
    assert "Do not treat historical logs" in message
    assert "declared primary metric" in message
    contract = json.loads((input_root / "egab_run_contract.json").read_text(encoding="utf-8"))
    assert contract["arm"] == "VERIFIED_POLICY_BRIEF"
    assert contract["mounted_artifacts"] == ["agent_brief.md", "policy_ir.json"]
    assert contract["mount_audit"]["selected_agent_brief_candidate"]["selected_candidate_id"] == "balanced_execution_packet"
    assert contract["mount_audit"]["selected_agent_brief_candidate"]["future_only_repair_spec_audit"]["validation_gates"] == [
        "validate_policy_ir"
    ]
    assert contract["pre_run_readiness"]["pre_existing_outputs"]["file_count_sampled"] == 1


def test_dry_run_preserves_benchmark_python_symlink_path(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    bin_dir = tmp_path / "benchmark-venv" / "bin"
    bin_dir.mkdir(parents=True)
    workspace.mkdir()
    make_task(task_root)
    python_link = bin_dir / "python"
    python_link.symlink_to(Path(sys.executable))

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "NO_BRIEF",
        "--seed",
        "1",
        "--device",
        "cpu",
        "--run-id",
        "benchmark_python_symlink",
        "--benchmark-python",
        str(python_link),
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 0, completed.stderr
    input_root = Path(json.loads(completed.stdout)["input_root"])
    contract = json.loads((input_root / "egab_run_contract.json").read_text(encoding="utf-8"))
    assert contract["benchmark_python"] == str(python_link.absolute())
    message = (input_root / "deepscientist_message.md").read_text(encoding="utf-8")
    assert f"Benchmark Python: {python_link.absolute()}" in message


def test_deepscientist_outcome_run_dry_run_rejects_free_text_with_policy_file(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    (workspace / "free_text_brief.md").write_text("# Free\n", encoding="utf-8")
    (workspace / "policy_ir.json").write_text("{}\n", encoding="utf-8")

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "FREE_TEXT_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_free",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("not allowed for FREE_TEXT_BRIEF: policy_ir.json" in error for error in payload["errors"])


def test_deepscientist_outcome_run_dry_run_prepares_diagnostic_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    make_task(task_root)
    cases = [
        ("SEARCH_ONLY", "search_only_brief.md"),
        ("IRRELEVANT_BRIEF", "irrelevant_brief.md"),
    ]
    for arm, filename in cases:
        workspace = tmp_path / arm
        workspace.mkdir()
        (workspace / filename).write_text(f"# {arm}\n", encoding="utf-8")

        completed = run_cli(
            "outcome-deepscientist-run",
            "--task-root",
            str(task_root),
            "--workspace",
            str(workspace),
            "--arm",
            arm,
            "--seed",
            "1",
            "--device",
            "0",
            "--run-id",
            f"run_{arm.lower()}",
            "--dry-run",
            "--overwrite",
        )

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        input_root = Path(payload["input_root"])
        assert payload["copied_artifacts"] == [filename]
        assert sorted(path.name for path in (input_root / "benchmark" / "egab_input").iterdir()) == [filename]
        message = (input_root / "deepscientist_message.md").read_text(encoding="utf-8")
        assert f"read `egab_input/{filename}`" in message


def test_deepscientist_outcome_run_dry_run_rejects_no_brief_with_diagnostic_brief(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    (workspace / "search_only_brief.md").write_text("# Search only\n", encoding="utf-8")

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "NO_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_no",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("not allowed for NO_BRIEF: search_only_brief.md" in error for error in payload["errors"])


def test_deepscientist_outcome_run_dry_run_rejects_no_brief_with_mount_audit_sidecar(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    write_json(workspace / "egab_mount_audit.json", {"selected_agent_brief_candidate": {"present": True}})

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "NO_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_no",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("not allowed for NO_BRIEF: egab_mount_audit.json" in error for error in payload["errors"])


def test_deepscientist_outcome_run_dry_run_rejects_invalid_verified_policy(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    (workspace / "agent_brief.md").write_text("# Agent brief\n", encoding="utf-8")
    write_json(workspace / "policy_ir.json", {"contract_version": "egab.policy_ir.v1"})

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "VERIFIED_POLICY_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_verified",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("workspace policy_ir.json contract error" in error for error in payload["errors"])


def test_deepscientist_outcome_run_dry_run_rejects_failed_mount_audit(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    make_task(task_root)
    (workspace / "agent_brief.md").write_text("# Agent brief\n", encoding="utf-8")
    write_json(workspace / "policy_ir.json", valid_policy_ir())
    write_json(
        workspace / "egab_mount_audit.json",
        {
            "contract_version": "egab.outcome_arm_artifacts.v1",
            "selected_agent_brief_candidate": {
                "present": True,
                "status": "failed",
                "errors": ["selected candidate future repair specs missing fields: artifact_targets"],
                "future_only_repair_spec_audit": {
                    "action_count": 1,
                    "spec_count": 1,
                    "required_fields_present": False,
                    "missing_fields": ["artifact_targets"],
                    "validation_gates": ["validate_policy_ir"],
                },
            },
        },
    )

    completed = run_cli(
        "outcome-deepscientist-run",
        "--task-root",
        str(task_root),
        "--workspace",
        str(workspace),
        "--arm",
        "VERIFIED_POLICY_BRIEF",
        "--seed",
        "1",
        "--device",
        "0",
        "--run-id",
        "run_verified",
        "--dry-run",
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("selected_agent_brief_candidate audit failed" in error for error in payload["errors"])
