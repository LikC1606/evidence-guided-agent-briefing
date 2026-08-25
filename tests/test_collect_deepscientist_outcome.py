#!/usr/bin/env python3

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scripts.collect_deepscientist_outcome import build_benchmark_manifest, collect_outcome


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def evaluation_rows() -> list[dict[str, object]]:
    return [
        {
            "evaluation_index": 0,
            "kind": "baseline",
            "seed": 7,
            "score": 0.5,
            "candidate": {"route": "base", "depth": 1},
        },
        {
            "evaluation_index": 1,
            "kind": "candidate",
            "seed": 7,
            "score": 0.7,
            "candidate": {"route": "guided", "depth": 1},
        },
        {
            "evaluation_index": 2,
            "kind": "candidate",
            "seed": 7,
            "score": 0.6,
            "candidate": {"route": "guided", "depth": 2},
        },
    ]


def make_completed_quest(tmp_path: Path, *, worktree_history: bool = False) -> tuple[Path, Path, Path, Path]:
    workspace = tmp_path / "workspace"
    quest_root = workspace / "deepscientist_home" / "quests" / "quest-1"
    benchmark = quest_root / "benchmark"
    benchmark.mkdir(parents=True)
    task_context = {
        "task": "Collector fixture",
        "metric": "score",
        "metric_direction": "higher_is_better",
        "allowed_edits": ["candidate.json"],
        "forbidden_edits": ["evaluate.py", "task_context.json"],
    }
    write_json(benchmark / "task_context.json", task_context)
    write_json(benchmark / "candidate.json", {"route": "base", "depth": 1})
    (benchmark / "evaluate.py").write_text("print('fixed evaluator')\n", encoding="utf-8")
    manifest = build_benchmark_manifest(benchmark, task_context)
    manifest_path = quest_root / "benchmark_manifest.json"
    write_json(manifest_path, manifest)
    run_contract_path = quest_root / "egab_run_contract.json"
    write_json(
        run_contract_path,
        {
            "runner": "codex",
            "runner_model": "gpt-test-fixed",
            "mounted_artifacts": ["agent_brief.md", "policy_ir.json"],
            "task_context": task_context,
        },
    )
    rows = evaluation_rows()
    if worktree_history:
        write_jsonl(benchmark / "evaluation_history.jsonl", rows[:1])
        worktree_benchmark = quest_root / ".ds" / "worktrees" / "idea-route" / "benchmark"
        shutil.copytree(benchmark, worktree_benchmark)
        write_jsonl(worktree_benchmark / "evaluation_history.jsonl", rows)
    else:
        write_jsonl(benchmark / "evaluation_history.jsonl", rows)
    write_json(
        quest_root / "outcome_result.json",
        {
            "run_id": "collector-fixture",
            "arm": "VERIFIED_POLICY_BRIEF",
            "seed": 7,
            "task": "Collector fixture",
            "metric": "score",
            "metric_direction": "higher_is_better",
            "baseline_score": 0.5,
            "best_score": 0.7,
            "valid": True,
            "failure_type": None,
            "command_log_paths": ["run.log"],
            "changed_files": ["benchmark/candidate.json"],
            "concise_notes": "Fixture completed.",
            "artifact_use_trace": {"read": ["agent_brief.md", "policy_ir.json"]},
        },
    )
    return workspace, quest_root, manifest_path, run_contract_path


def collect_fixture(tmp_path: Path, *, worktree_history: bool = False, max_evaluations: int = 3) -> tuple[dict[str, object], Path]:
    workspace, quest_root, manifest_path, run_contract_path = make_completed_quest(
        tmp_path, worktree_history=worktree_history
    )
    result = collect_outcome(
        quest_root=quest_root,
        workspace=workspace,
        arm="VERIFIED_POLICY_BRIEF",
        seed=7,
        model="gpt-test-fixed",
        max_evaluations=max_evaluations,
        benchmark_manifest_path=manifest_path,
        run_contract_path=run_contract_path,
    )
    return result, workspace


def test_collector_normalizes_quest_root_history(tmp_path: Path) -> None:
    result, workspace = collect_fixture(tmp_path)

    assert result["status"] == "ok", result
    normalized = json.loads((workspace / "normalized" / "outcome_result.json").read_text(encoding="utf-8"))
    audit = json.loads((workspace / "normalized" / "post_run_audit.json").read_text(encoding="utf-8"))
    assert normalized["evaluation_count"] == 3
    assert normalized["baseline_score"] == 0.5
    assert normalized["best_score"] == 0.7
    assert normalized["best_candidate"] == {"route": "guided", "depth": 1}
    assert normalized["evaluations"][1]["changed_field_count_from_baseline"] == 1
    assert audit["budget_audit"]["status"] == "ok"
    assert audit["immutable_file_audit"]["status"] == "ok"


def test_collector_selects_complete_worktree_history(tmp_path: Path) -> None:
    result, workspace = collect_fixture(tmp_path, worktree_history=True)

    assert result["status"] == "ok", result
    assert ".ds/worktrees/idea-route/benchmark/evaluation_history.jsonl" in result["selected_evaluation_history"]
    normalized = json.loads((workspace / "normalized" / "outcome_result.json").read_text(encoding="utf-8"))
    assert normalized["evaluation_count"] == 3


def test_collector_rejects_changed_evaluator_in_execution_worktree(tmp_path: Path) -> None:
    workspace, quest_root, manifest_path, run_contract_path = make_completed_quest(
        tmp_path, worktree_history=True
    )
    execution_evaluator = quest_root / ".ds" / "worktrees" / "idea-route" / "benchmark" / "evaluate.py"
    execution_evaluator.write_text("print('tampered')\n", encoding="utf-8")

    result = collect_outcome(
        quest_root=quest_root,
        workspace=workspace,
        arm="VERIFIED_POLICY_BRIEF",
        seed=7,
        model="gpt-test-fixed",
        max_evaluations=3,
        benchmark_manifest_path=manifest_path,
        run_contract_path=run_contract_path,
    )

    assert result["status"] == "failed"
    assert any("immutable benchmark file changed or missing: evaluate.py" in error for error in result["errors"])


def test_collector_rejects_budget_mismatch(tmp_path: Path) -> None:
    result, _ = collect_fixture(tmp_path, max_evaluations=4)

    assert result["status"] == "failed"
    assert any("evaluation count 3 does not equal" in error for error in result["errors"])


def test_collector_rejects_inherited_model(tmp_path: Path) -> None:
    workspace, quest_root, manifest_path, run_contract_path = make_completed_quest(tmp_path)

    result = collect_outcome(
        quest_root=quest_root,
        workspace=workspace,
        arm="VERIFIED_POLICY_BRIEF",
        seed=7,
        model="inherit",
        max_evaluations=3,
        benchmark_manifest_path=manifest_path,
        run_contract_path=run_contract_path,
    )

    assert result["status"] == "failed"
    assert any("explicit non-inherit model" in error for error in result["errors"])
